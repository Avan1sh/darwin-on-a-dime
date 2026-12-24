"""Rehearse the whole experiment on invented models, for free.

    python -m agents.practice.race                 200 races at three budgets
    python -m agents.practice.race --tree tree.html   also draw one family tree

The search, the final decision and the races are the real code. Only the models are
invented, so nothing here is a result. See world.py.
"""

import argparse
from concurrent.futures import ProcessPoolExecutor

from ..experiment.races import BUDGETS, Lab, race_all, summary
from .world import UNSEEN, World


def practice_lab(seed):
    """Every seed is a different invented world."""
    return Lab(World(seed).run, judge=UNSEEN)


def race(job):
    budget, seed = job
    return race_all(practice_lab(seed), budget, seed)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--races", type=int, default=200)
    parser.add_argument("--budgets", type=float, nargs="+", default=BUDGETS)
    parser.add_argument("--first-seed", type=int, default=0)
    parser.add_argument("--tree", metavar="FILE", help="write one family tree as a web page")
    args = parser.parse_args()

    if args.tree:
        from ..experiment.tree import write_tree
        note = "The models here are invented, so these numbers are not results."
        write_tree(args.tree, practice_lab(args.first_seed), max(args.budgets), args.first_seed, note)
        print(f"Family tree written to {args.tree}\n")

    print("PRACTICE DATA: model behaviour is invented. Do not quote as a result.\n")
    jobs = [(budget, args.first_seed + number) for budget in args.budgets for number in range(args.races)]
    with ProcessPoolExecutor() as pool:
        print("\n".join(summary(list(pool.map(race, jobs, chunksize=5)))))


if __name__ == "__main__":
    main()
