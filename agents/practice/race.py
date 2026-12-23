"""Race evolution against random search with equal money.

    python -m agents.practice.race                 200 races at three budgets
    python -m agents.practice.race --tree tree.html   also draw one family tree

The search code is the real one, from agents/evolution. Everything about the models is
invented. See world.py.
"""

import argparse
import random
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from math import comb
from statistics import mean

from ..evolution.bench import Bench
from ..evolution.choose import CHOOSE, MARGIN, search_and_choose
from ..evolution.genome import START
from ..evolution.prices import PICO
from ..evolution.search import METHODS, SEARCH, fair_reward
from .world import World

BUDGETS = (0.50, 1.00, 2.00)


def run_method(name, world, budget, seed):
    """(winning genome, every agent tried)"""
    accuracy = mean(world.run(START, i)[0] for i in SEARCH)
    start_marks = [world.run(START, i)[0] for i in CHOOSE]
    winner, agents = search_and_choose(
        METHODS[name], Bench(world.run), int(budget * PICO), fair_reward(accuracy, world.cost(START)),
        start_marks, world.cost(START), random.Random(f"{name}-{seed}"),
    )
    return (winner.genome if winner else START), agents


def judge(world, genome):
    """(cost per job, passed) on unseen invoices. A failed pick saves nothing."""
    passed = world.unseen_accuracy(genome) >= world.unseen_accuracy(START) - MARGIN
    return (world.cost(genome) if passed else world.cost(START)), passed


def race(budget, seed):
    """One race in one invented world. All methods get the same world and money."""
    world = World(seed)
    results = {}
    for name in METHODS:
        genome, _ = run_method(name, world, budget, seed)
        results[name] = (*judge(world, genome), world.cost(START), genome == START)
    return results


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
            results = list(pool.map(partial(race, budget), seeds, chunksize=5))
            print(f"${budget:.2f} per race, {len(results)} races")
            for name in results[0]:
                cost = mean(r[name][0] / r[name][2] for r in results)
                failed = mean(not r[name][1] for r in results)
                kept = mean(r[name][3] for r in results)
                print(f"  {name:<11} final cost {cost:4.0%} of the starting agent, {failed:4.0%} of races "
                      f"pick a failure, {kept:4.0%} find nothing")
            for rival in ("random", "early stop"):
                win, lose, tie = compare(results, rival)
                print(f"  evolution v {rival:<11} {win} won, {lose} lost, {tie} tied "
                      f"(p = {sign_test(win, lose):.3g})")
            print()


if __name__ == "__main__":
    main()
