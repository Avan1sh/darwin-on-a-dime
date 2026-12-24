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

**Why single-row updates:** all jobs of a run share one row. With DynamoDB transactions, two jobs that touch it at the same moment cancel each other, and a timing model of 480 parallel jobs lost over a third of them. DynamoDB applies single-row updates one after another instead. The rules that keep the money right without transactions are at the top of `ledger.py`.

**Use `dynamodb_client()`.** An ordinary boto3 client repeats requests by itself, and a refund to the run must not be sent twice.

**Known limits**
- If a worker dies in the middle of a job, its money stays set aside and the job stays unfinished. If that happens in the last step, the agent has already been charged and paid, but there is no ledger entry. The agent's own totals (`model_cost`, `compute_cost`, `rewards`, `penalties`) still explain its balance.
- One DynamoDB row takes about 1,000 small writes a second. A job writes to the run's row about four times, so a run can handle roughly 250 jobs a second. Beyond that, DynamoDB slows jobs down.
- The spending limit leaves out the ledger's own DynamoDB writes. A job makes 10 to 15 write units, or about $0.04 to $0.05 per 5,760 jobs at $0.625 per million. That is around a tenth of the cost of a Nova Micro run. Agents are not charged for it, because it is the cost of measuring them, but the bill check has to include it.

## Runner

`runner.py` runs one job: one agent reads one invoice. It sets money aside for compute, calls `solve`, marks the answer and charges what the job used. `handler.py` is the Lambda function around it, one per memory size.

- **Time limit:** a job over 6 seconds is wrong. Waiting for a busy model or for money does not count towards the limit, but the agent still pays for that compute.
- **Reward and penalty:** a right answer earns the reward and a wrong one costs the penalty. A model failure on AWS costs no penalty. The full table is in `contracts/README.md`.
- **Not the agent's fault:** `RunStopped` means the run reached its limit, and `MoneyOnHold` means other running jobs hold the money. The job is paused without a result. A later try adds to the same job, so it still gets one result and one ledger entry.
- **Compute is measured, not read from the bill.** The time runs from the start of the job, so it leaves out Lambda's own start-up. The bill check has to show how much that matters.

## Tests

The tests use a simulated DynamoDB and fake model replies, so they need no AWS account:

```
pip install -r cloud/requirements-dev.txt
python -m unittest discover -s cloud/tests -t .
```
