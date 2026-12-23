"""The final decision, taken in the same way for every search method.

The best of many agents on 40 invoices is partly just the luckiest one. So a candidate
starts again on the choosing invoices, which played no part in the search, and has to
show that it is good enough instead of only looking good enough.
"""

from math import sqrt

from ..invoices.generate import SPLITS

CHOOSE = SPLITS["choose"]
SHARE = 0.5  # part of the budget kept back for this step
MARGIN = 0.02  # how far below the starting agent still passes
CONFIDENCE = 1.645  # standard errors: a true failure passes about 1 time in 20
STEP = 40  # invoices between two looks at a candidate
MIN_JOBS = 10  # agents with fewer search jobs are not considered


def search_and_choose(method, bench, budget, reward, start_marks, start_cost, rng):
    """Spend one budget. Returns (winner or None, every agent tried)."""
    kept_back = int(budget * SHARE)
    agents = method(bench, budget - kept_back, reward, rng)
    return pick_winner(bench, kept_back, agents, reward, start_marks, start_cost), agents


def pick_winner(bench, money, agents, reward, start_marks, start_cost):
    """The cheapest agent shown to match the starting agent, or None to keep that one.

    `start_marks` says for each choosing invoice whether the starting agent was right.
    """
    run = bench.open_run(money)
    winner, price_to_beat = None, start_cost
    ready = [agent for agent in agents if agent.jobs >= MIN_JOBS]
    for agent in sorted(ready, key=lambda a: a.profit(reward), reverse=True):
        if agent.cost < price_to_beat:
            run.open_agent(agent, money)
            passed = _passes(run, agent, start_marks)
            if run.stopped:
                break
            if passed:
                winner, price_to_beat = agent, agent.cost
    return winner


def _passes(run, agent, start_marks):
    marks = []
    while len(marks) < len(CHOOSE):
        [outcomes] = run.work([(agent, CHOOSE[len(marks):len(marks) + STEP])])
        if run.stopped:
            return False
        marks += [outcome.correct for outcome in outcomes]
        gap, error = compare(marks, start_marks[:len(marks)])
        if gap + error < -MARGIN:
            return False  # probably too weak, so save the money
    return gap - CONFIDENCE * error >= -MARGIN


def compare(marks, start_marks):
    """(accuracy minus the starting agent's, standard error of that).

    Both read the same invoices, so only those where they disagree say anything.
    """
    won = sum(a and not b for a, b in zip(marks, start_marks))
    lost = sum(b and not a for a, b in zip(marks, start_marks))
    # The 1 keeps the error above zero when they never disagree.
    return (won - lost) / len(marks), sqrt(won + lost + 1) / len(marks)
