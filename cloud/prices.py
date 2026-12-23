"""AWS list prices for us-east-1, in whole picodollars. 1 US dollar = 10**12 picodollars."""

# Publication dates of the Bedrock and Lambda price lists these numbers come from.
PRICE_LIST_VERSION = "bedrock-2026-12-22/lambda-2026-12-10"

# Genome model name: (Bedrock id, price per input token, price per output token).
# Nova 2 Lite has no single-region option in us-east-1, so it uses the US profile.
MODELS = {
    "nova-micro": ("amazon.nova-micro-v1:0", 35_000, 140_000),
    "nova-lite": ("amazon.nova-lite-v1:0", 60_000, 240_000),
    "gpt-oss-20b": ("openai.gpt-oss-20b-1:0", 70_000, 300_000),
    "gemma-3-12b": ("google.gemma-3-12b-it", 90_000, 290_000),
    "nova-2-lite": ("us.amazon.nova-2-lite-v1:0", 330_000, 2_750_000),
}

LAMBDA_GB_SECOND = 13_333_400  # Arm
LAMBDA_REQUEST = 200_000


def model_cost(model, input_tokens, output_tokens):
    _, input_price, output_price = MODELS[model]
    return input_tokens * input_price + output_tokens * output_price


def compute_cost(memory_mb, billed_ms):
    """One Lambda run at list price. The free tier is ignored on purpose."""
    return memory_mb * billed_ms * LAMBDA_GB_SECOND // (1024 * 1000) + LAMBDA_REQUEST
