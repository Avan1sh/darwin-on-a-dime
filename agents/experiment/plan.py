"""List the first jobs to record: every setup on the 40 search invoices, and the starting agent on more.

    python -m agents.experiment.plan --out data/jobs.jsonl
    python -m agents.experiment.plan --model nova-micro --prompt_id p1 p4     only a part

Later rounds are listed by `agents.experiment.races` itself, which knows what it misses.
"""

import argparse

from ..evolution.genome import GENES
from .races import first_jobs, write_jobs


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default="data/jobs.jsonl")
    for gene, values in GENES.items():
        if gene not in ("memory_mb", "checking_step"):
            parser.add_argument(f"--{gene}", type=type(values[0]), nargs="+", choices=values, default=values)
    parser.add_argument("--no-check", action="store_true", help="leave out setups with a checking step")
    args = parser.parse_args()

    genes = {gene: tuple(v for v in values if v in getattr(args, gene, values)) for gene, values in GENES.items()}
    if args.no_check:
        genes["checking_step"] = (False,)
    jobs = first_jobs(genes)
    write_jobs(args.out, jobs)
    print(f"{len(jobs):,} jobs written to {args.out}")


if __name__ == "__main__":
    main()
