"""What one job costs, at the AWS list prices in KV's `cloud/prices.py`."""

from cloud.prices import compute_cost, model_cost

PICO = 10**12  # picodollars in one US dollar


def job_cost(model, input_tokens, output_tokens, memory_mb, billed_ms):
    return model_cost(model, input_tokens, output_tokens) + compute_cost(memory_mb, billed_ms)
