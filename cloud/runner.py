"""Run one job: one agent reads one invoice, is marked and pays for it.

The error names are agreed in contracts/README.md.
"""

import json
import math
import time

from botocore.exceptions import BotoCoreError, ClientError

from agents.invoices.score import score

from .ledger import USAGE, CannotAfford, MoneyOnHold, RunStopped
from .metered import CallModel, ModelFailed, OutOfTime
from .prices import compute_cost

LIMIT_MS = 6000  # a slower job counts as wrong

# AWS failed, or the agent is already bankrupt. Anything else that is not right is penalised.
NO_PENALTY = {"model_error", "cannot_afford"}


def run_job(
    ledger, bedrock, solve, agent_id, genome, invoice, answer, reward, penalty, clock=time.monotonic, sleep=time.sleep
):
    """Return (job result, ledger entry).

    Raises MoneyOnHold if the job should be tried again later, and RunStopped if the run
    is over. Neither is the agent's fault, so there is no result, but what the try used
    is charged. Raises AlreadyExists if the job is finished or another worker has it.
    """
    started = clock()

    def elapsed_ms():
        return math.ceil((clock() - started) * 1000)

    def out_of_time(waited):
        return elapsed_ms() - waited * 1000 > LIMIT_MS

    job = ledger.open_job(agent_id, invoice["invoice_id"])
    call_model = CallModel(bedrock, job, genome, sleep, out_of_time)
    correct, error = False, None

    def used():
        billed_ms = elapsed_ms()
        usage = {
            "input_tokens": call_model.input_tokens,
            "output_tokens": call_model.output_tokens,
            "billed_ms": billed_ms,
        }
        return compute_cost(genome["memory_mb"], billed_ms), usage

    try:
        job.reserve(compute_cost(genome["memory_mb"], LIMIT_MS))
        marks = score(json.dumps(solve(genome, invoice, call_model)), answer)
        correct, error = marks["correct"], marks["error"]
    except (MoneyOnHold, RunStopped):
        job.pause(*used())
        raise
    except CannotAfford:
        error = "cannot_afford"
    except ModelFailed:
        error = "model_error"
    except OutOfTime:
        error = "timeout"
    except (ClientError, BotoCoreError):
        raise  # the ledger is unreachable, which says nothing about the agent
    except Exception as problem:
        print(f"solve failed on {invoice['invoice_id']}: {problem!r}")
        error = "agent_error"
    if error != "cannot_afford" and out_of_time(call_model.waited):
        correct, error = False, "timeout"

    cost, usage = used()
    reward = reward if correct else 0
    penalty = 0 if correct or error in NO_PENALTY else penalty
    entry = job.finish(
        cost, reward, penalty, usage, genome_id=genome["genome_id"], correct=correct, error=error
    )
    result = {
        "run_id": ledger.run_id,
        "agent_id": agent_id,
        "genome_id": genome["genome_id"],
        "invoice_id": invoice["invoice_id"],
        "correct": correct,
        **{name: job.totals[name] for name in USAGE},
        "error": error,
    }
    return result, entry
