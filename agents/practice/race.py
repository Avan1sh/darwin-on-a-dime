"""Race evolution against random search with equal money.

    python -m agents.practice.race                 200 races at three budgets
    python -m agents.practice.race --tree tree.html   also draw one family tree

Everything about the models is invented. See world.py.
"""

import argparse
import random
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from math import comb
from statistics import mean

from .genome import START
from .search import ACCURACY_MARGIN, early_stop, evolve, random_search
from .world import PICO, World

BUDGETS = (0.50, 1.00, 2.00)


def judge(world, genome):
    """(cost per job, passed) on unseen invoices. A failed pick saves nothing."""
    passed = world.unseen_accuracy(genome) >= world.unseen_accuracy(START) - ACCURACY_MARGIN
    return (world.cost(genome) if passed else world.cost(START)), passed


def race(budget, choosing, seed):
    """One race in one invented world. All methods get the same world and money."""
    world, money = World(seed), int(budget * PICO)
    picks = {
        "evolution": evolve(world, money, random.Random(f"evolve-{seed}"), choosing)[0],
        "random": random_search(world, money, random.Random(f"random-{seed}"), choosing),
        "early stop": early_stop(world, money, random.Random(f"early-{seed}"), choosing),
    }
    return {name: (*judge(world, g), world.cost(START)) for name, g in picks.items()}


def compare(results, rival):
    """Wins, losses and ties for evolution. Within 1% counts as a tie."""
    win = lose = 0
    for r in results:
        ours, theirs = r["evolution"][0], r[rival][0]
        win += ours < theirs * 0.99
        lose += theirs < ours * 0.99
    return win, lose, len(results) - win - lose


def sign_test(win, lose):
    """Chance of a split at least this uneven if both methods were equally good."""
    n = win + lose
    tail = sum(comb(n, k) for k in range(max(win, lose), n + 1)) / 2**n if n else 1
    return min(1.0, 2 * tail)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--races", type=int, default=200)
    parser.add_argument("--budgets", type=float, nargs="+", default=BUDGETS)
    parser.add_argument("--choosing", type=int, default=360,
                        help="fresh invoices used to choose the winner (default 360)")
    parser.add_argument("--first-seed", type=int, default=0)
    parser.add_argument("--tree", metavar="FILE", help="write one family tree as a web page")
    args = parser.parse_args()

    if args.tree:
        from .tree import write_tree
        write_tree(args.tree, args.first_seed, max(args.budgets))
        print(f"Family tree written to {args.tree}\n")

    print("PRACTICE DATA: model behaviour is invented. Do not quote as a result.\n")
    seeds = range(args.first_seed, args.first_seed + args.races)
    with ProcessPoolExecutor() as pool:
        for budget in args.budgets:
            results = list(pool.map(partial(race, budget, args.choosing), seeds, chunksize=5))
            print(f"${budget:.2f} per race, {len(results)} races")
            for name in results[0]:
                cost = mean(r[name][0] / r[name][2] for r in results)
                failed = mean(not r[name][1] for r in results)
                print(f"  {name:<11} final cost {cost:4.0%} of the starting agent, "
                      f"{failed:4.0%} of picks fail on unseen invoices")
            for rival in ("random", "early stop"):
                win, lose, tie = compare(results, rival)
                print(f"  evolution v {rival:<11} {win} won, {lose} lost, {tie} tied "
                      f"(p = {sign_test(win, lose):.3g})")
            print()


if __name__ == "__main__":
    main()
