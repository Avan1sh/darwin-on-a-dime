# Cloud
AWS infrastructure, metered model calls, the ledger and the run controller. Owner: KV.

## Check the models

`check_models.py` sends one tiny prompt to each of the five models and shows its price. All five together cost well under one cent. Run `python3 cloud/check_models.py` in AWS CloudShell, which is already signed in, so no keys are needed.

## Ledger and `call_model`

| File | What it does |
| --- | --- |
| `prices.py` | AWS list prices in picodollars, and the Bedrock id of each model |
| `ledger.py` | Balances, bankruptcy and the run's spending limit, in one DynamoDB table |
| `metered.py` | `call_model`: reserves the worst-case cost, calls Bedrock, then charges the real cost |

For each job, the runner will:

1. Call `ledger.open_job(agent_id, invoice_id)`, then `job.reserve(...)` for the most its compute could cost.
2. Pass `CallModel(bedrock_client(), job, genome)` to `solve` as `call_model`.
3. Call `job.finish(compute_cost, reward)`, which returns the ledger entry.

`RunStopped` means the run reached its limit, and `MoneyOnHold` means other running jobs hold the money. Neither is the agent's fault, so neither counts as a wrong answer.

**What the spending limit leaves out:** the ledger's own DynamoDB writes. Each job makes about 25 write units, or roughly $0.09 per 5,760 jobs at $0.625 per million. That is about a fifth of the cost of a Nova Micro run. Agents are not charged for it, because it is the cost of measuring them, but the bill check has to include it.

The tests use a simulated DynamoDB and fake model replies, so they need no AWS account:

```
pip install -r cloud/requirements-dev.txt
python -m unittest discover -s cloud/tests -t .
```
