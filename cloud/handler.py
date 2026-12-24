"""The AWS Lambda function. There is one per memory size, all with this code.

The event is `{"run_id", "agent_id", "genome", "invoice_index", "reward_pusd",
"penalty_pusd"}`. The answer is `{"state": "finished", "result", "entry"}`,
`{"state": "paused"}` to try again later, or `{"state": "stopped"}` when the run is over.

Set the function's own timeout to 30 seconds, well above the job limit, so that a slow
job can still be charged and recorded.
"""

import os

from agents.invoices.generate import make_invoice
from agents.reader.solve import solve

from .ledger import Ledger, MoneyOnHold, RunStopped, dynamodb_client
from .metered import bedrock_client
from .runner import LIMIT_MS, run_job

clients = {}  # kept between jobs, because making them takes time that agents pay for


def handler(event, context):
    genome = event["genome"]
    if genome["memory_mb"] != int(context.memory_limit_in_mb):
        raise ValueError(f"This function has {context.memory_limit_in_mb} MB, but the genome has {genome['memory_mb']}")
    if not clients:
        clients["dynamodb"] = dynamodb_client()
        clients["bedrock"] = bedrock_client(read_timeout=LIMIT_MS / 1000)
    ledger = Ledger(clients["dynamodb"], os.environ["LEDGER_TABLE"], event["run_id"])
    invoice, row = make_invoice(event["invoice_index"])
    try:
        result, entry = run_job(
            ledger, clients["bedrock"], solve, event["agent_id"], genome, invoice, row["answer"],
            event["reward_pusd"], event["penalty_pusd"],
        )
    except MoneyOnHold:
        return {"state": "paused"}
    except RunStopped:
        return {"state": "stopped"}
    return {"state": "finished", "result": result, "entry": entry}
