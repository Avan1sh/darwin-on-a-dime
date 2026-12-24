"""The final test: does the evolved agent match the starting agent on unseen invoices?

    python -m agents.experiment.final data/final.jsonl --winner <genome id>

The file holds the recorded jobs of these two agents on the 1,000 unseen invoices. Run
this once, for one winner chosen before anybody looked at the file. Trying a second
winner on the same invoices would turn them into choosing invoices.
"""

import argparse
import json
from statistics import mean, stdev

from ..evolution.choose import CONFIDENCE, MARGIN, compare
from ..evolution.genome import START, Genome
from ..evolution.prices import job_cost
from ..evolution.record import LIMIT_MS
from ..invoices.generate import SPLITS

UNSEEN = SPLITS["unseen"]


def load(path):
    """{genome id: {invoice id: (correct, cost)}}, at the memory size each job really had."""
    jobs = {}
    with open(path, encoding="utf-8") as lines:
        for row in map(json.loads, lines):
            if row["error"] != "model_error":  # AWS failed, so this job has to be run again
                genome = Genome.from_id(row["genome_id"])
                correct = row["correct"] and row["billed_ms"] <= LIMIT_MS
                cost = job_cost(genome.model, row["input_tokens"], row["output_tokens"], genome.memory_mb, row["billed_ms"])
                jobs.setdefault(genome.genome_id, {})[row["invoice_id"]] = correct, cost
    return jobs


def final_test(jobs, winner, start):
    """Everything the report needs to say about one winner."""
    wanted = [f"inv-{invoice:04d}" for invoice in UNSEEN]
    for genome_id in (winner, start):
        if missing := [name for name in wanted if name not in jobs.get(genome_id, {})]:
            raise SystemExit(f"{genome_id} has no result for {len(missing)} invoices, such as {missing[0]}")
    ours, theirs = ([jobs[genome_id][name] for name in wanted] for genome_id in (winner, start))
    marks, start_marks = ([correct for correct, _ in done] for done in (ours, theirs))
    gap, error = compare(marks, start_marks)
    saved = [before - after for (_, after), (_, before) in zip(ours, theirs)]
    start_cost = mean(cost for _, cost in theirs)
    return {
        "invoices": len(UNSEEN),
        "accuracy": mean(marks), "start_accuracy": mean(start_marks),
        "gap": gap, "gap_at_worst": gap - CONFIDENCE * error,
        "passed": gap - CONFIDENCE * error >= -MARGIN,
        "cost_pusd": mean(cost for _, cost in ours), "start_cost_pusd": start_cost,
        "saving": mean(saved) / start_cost,
        "saving_error": stdev(saved) / len(saved) ** 0.5 / start_cost,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("rows", help="recorded job results of both agents")
    parser.add_argument("--winner", required=True, metavar="GENOME_ID")
    parser.add_argument("--start", default=START.genome_id, metavar="GENOME_ID", help="default: the usual starting agent")
    args = parser.parse_args()
    result = final_test(load(args.rows), args.winner, args.start)
    print(json.dumps(result, indent=2))
    print(f"\nThe evolved agent gets {result['accuracy']:.1%} right and the starting agent {result['start_accuracy']:.1%}. "
          f"It costs {result['saving']:.0%} less per invoice.")
    print("PASS: we can be about 95% sure that it is within 2 points of the starting agent."
          if result["passed"] else "FAIL: it was not shown to be within 2 points of the starting agent.")


if __name__ == "__main__":
    main()
