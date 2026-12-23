"""Send one tiny prompt to each of the five models and show its price.

    python3 cloud/check_models.py

Needs boto3 and AWS sign-in, both of which AWS CloudShell already has.
All five calls together cost well under one cent.
"""

import re

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

REGION = "us-east-1"
MAX_OUTPUT_TOKENS = 300  # gpt-oss reasons before it answers, so it needs some room

# Genome name: (Bedrock id, picodollars per input token, picodollars per output token).
# Prices: AWS list for us-east-1, published 22 December 2026.
# Nova 2 Lite has no single-region option there, so it uses the US profile.
MODELS = {
    "nova-micro": ("amazon.nova-micro-v1:0", 35_000, 140_000),
    "nova-lite": ("amazon.nova-lite-v1:0", 60_000, 240_000),
    "gpt-oss-20b": ("openai.gpt-oss-20b-1:0", 70_000, 300_000),
    "gemma-3-12b": ("google.gemma-3-12b-it", 90_000, 290_000),
    "nova-2-lite": ("us.amazon.nova-2-lite-v1:0", 330_000, 2_750_000),
}


def check(client, name):
    """Return (reply text, input tokens, output tokens, cost in picodollars)."""
    model_id, input_price, output_price = MODELS[name]
    response = client.converse(
        modelId=model_id,
        messages=[{"role": "user", "content": [{"text": "Reply with the single word: ready"}]}],
        inferenceConfig={"maxTokens": MAX_OUTPUT_TOKENS},
    )
    blocks = response["output"]["message"]["content"]
    text = "".join(block.get("text", "") for block in blocks).strip()  # skips reasoning blocks
    used = response["usage"]
    cost = used["inputTokens"] * input_price + used["outputTokens"] * output_price
    return text, used["inputTokens"], used["outputTokens"], cost


def main():
    client = boto3.client("bedrock-runtime", region_name=REGION, config=Config(read_timeout=30))
    working = total = 0
    for name in MODELS:
        try:
            text, tokens_in, tokens_out, cost = check(client, name)
        except (BotoCoreError, ClientError) as error:
            # AWS errors can contain the account number, and this output may be shared.
            print(f"FAILED  {name:<12} {re.sub(r'[0-9]{12}', '<account>', str(error))}")
            continue
        total += cost
        if not text:
            print(f"FAILED  {name:<12} replied with no text ({tokens_out} output tokens)")
            continue
        working += 1
        print(f"OK      {name:<12} {tokens_in} in, {tokens_out} out, ${cost / 10**12:.8f}  {text[:40]!r}")
    print(f"{working} of {len(MODELS)} models work. Total cost ${total / 10**12:.8f}")
    return 0 if working == len(MODELS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
