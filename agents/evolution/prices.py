"""AWS list prices for us-east-1, in whole picodollars. 1 US dollar = 10**12 picodollars.

These are the same numbers as KV's `cloud/prices.py`. Import that one once it is on main.
"""

PICO = 10**12

# (per input token, per output token). $0.035 per million tokens is 35,000 each.
TOKEN = {
    "nova-micro": (35_000, 140_000),
    "nova-lite": (60_000, 240_000),
    "gpt-oss-20b": (70_000, 300_000),
    "gemma-3-12b": (90_000, 290_000),
    "nova-2-lite": (330_000, 2_750_000),
}
LAMBDA_GB_SECOND = 13_333_400  # Arm
LAMBDA_REQUEST = 200_000


def job_cost(model, input_tokens, output_tokens, memory_mb, billed_ms):
    price_in, price_out = TOKEN[model]
    compute = memory_mb * billed_ms * LAMBDA_GB_SECOND // (1024 * 1000) + LAMBDA_REQUEST
    return input_tokens * price_in + output_tokens * price_out + compute
