"""Run the real `solve()`, save what happened, and replay it for free.

A race asks for thousands of jobs and the experiment needs hundreds of races. Each
setup therefore reads each invoice once, and every race reads the saved results.

A saved row is a job result as in contracts/job_result.schema.json, which KV's runner
already writes. The genome id spells out the genes, so the rows need nothing else.
"""

import json
import math
import time
from collections import Counter, defaultdict
from dataclasses import replace
from statistics import mean

from ..invoices.generate import make_invoice
from ..invoices.score import score
from ..reader.solve import solve
from .genome import Genome
from .prices import job_cost

LIMIT_MS = 6000  # a slower job counts as wrong

# Memory cannot change what a model answers, only how long the job takes. So record at
# the fastest size, time the other sizes on a few invoices, and work out the rest.
RECORD_AT_MB = 2048


def run_job(genome, index, make_call_model, run_id="local", agent_id="local"):
    """One real job without AWS, as a job result.

    `make_call_model(record, used)` returns a `call_model` that adds its tokens to
    `used["in"]` and `used["out"]`, like the one in reader/try_local.py.
    """
    invoice, row = make_invoice(index)
    record, used, started = genome.record(), Counter(), time.monotonic()
    marks = score(json.dumps(solve(record, invoice, make_call_model(record, used))), row["answer"])
    return {"run_id": run_id, "agent_id": agent_id, "genome_id": genome.genome_id,
            "invoice_id": invoice["invoice_id"], "correct": marks["correct"],
            "input_tokens": used["in"], "output_tokens": used["out"],
            "billed_ms": math.ceil((time.monotonic() - started) * 1000), "error": marks["error"]}


class Table:
    """Recorded job results that can stand in for running the jobs again."""

    def __init__(self, rows):
        self.rows = {}
        for row in rows:
            self.rows[Genome.from_id(row["genome_id"]), row["invoice_id"]] = row
        slower = defaultdict(list)
        for (genome, invoice_id), row in self.rows.items():
            recorded = self.rows.get((replace(genome, memory_mb=RECORD_AT_MB), invoice_id))
            if recorded:
                slower[genome.memory_mb].append(row["billed_ms"] - recorded["billed_ms"])
        self.extra_ms = {memory: mean(times) for memory, times in slower.items()}

    def run(self, genome, invoice):
        """(correct, cost). A KeyError names a job or a memory size that nobody recorded."""
        row = self.rows[replace(genome, memory_mb=RECORD_AT_MB), f"inv-{invoice:04d}"]
        billed_ms = max(1, round(row["billed_ms"] + self.extra_ms[genome.memory_mb]))
        cost = job_cost(genome.model, row["input_tokens"], row["output_tokens"], genome.memory_mb, billed_ms)
        return row["correct"] and billed_ms <= LIMIT_MS, cost
