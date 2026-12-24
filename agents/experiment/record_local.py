"""Record jobs with a free model on your own computer, to rehearse without AWS.

    python -m agents.experiment.record_local data/jobs.jsonl --plays nova-micro --model gemma3:1b

The local model plays the part of one AWS model: it answers, and the race charges the
AWS price. `run_id` says who really answered, so such rows cannot pass for real ones.
Jobs already in the output file are skipped, so you can stop and go on later.
"""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..evolution.genome import Genome
from ..evolution.record import run_job
from ..reader.try_local import make_call_model

# A computer at home is much slower than AWS, so its times would break the 6-second limit.
# These are guesses, and they only matter for the small part of the cost that is compute.
START_MS, MS_PER_TOKEN = 400, 7


def record(genome, invoice, url, model):
    def make(record, used):
        return make_call_model(url, model, record["max_output_tokens"], used)

    row = run_job(genome, invoice, make, run_id=f"local {model} as {genome.model}")
    calls = 2 if genome.checking_step else 1
    return row | {"billed_ms": calls * START_MS + MS_PER_TOKEN * row["output_tokens"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("jobs", help="from agents.experiment.plan or races")
    parser.add_argument("--out", default="data/table.jsonl")
    parser.add_argument("--plays", required=True, help="record the jobs of this AWS model")
    parser.add_argument("--model", required=True, help="the name of the local model")
    parser.add_argument("--url", default="http://localhost:11434/v1", help="default: Ollama")
    parser.add_argument("--workers", type=int, default=1, help="how many jobs at the same time")
    args = parser.parse_args()

    out = Path(args.out)
    done = set()
    if out.exists():
        rows = map(json.loads, out.read_text(encoding="utf-8").splitlines())
        done = {(row["genome_id"], row["invoice_id"]) for row in rows}
    jobs = []
    for job in map(json.loads, Path(args.jobs).read_text(encoding="utf-8").splitlines()):
        genome, invoice = Genome.from_id(job["genome"]["genome_id"]), job["invoice_index"]
        if genome.model == args.plays and (genome.genome_id, f"inv-{invoice:04d}") not in done:
            jobs.append((genome, invoice))
    print(f"{len(jobs):,} jobs to do")
    with open(out, "a", encoding="utf-8") as file, ThreadPoolExecutor(args.workers) as pool:
        for number, row in enumerate(pool.map(lambda job: record(*job, args.url, args.model), jobs), 1):
            file.write(json.dumps(row) + "\n")
            file.flush()
            if number % 20 == 0:
                print(f"{number:,} done", flush=True)


if __name__ == "__main__":
    main()
