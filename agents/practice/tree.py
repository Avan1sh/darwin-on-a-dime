"""Draw one evolution run as a family tree on a self-contained web page."""

import json
from pathlib import Path

from ..evolution.genome import START
from ..evolution.prices import PICO
from .race import judge, run_method
from .world import World

PAGE = Path(__file__).with_name("tree.html")


def write_tree(path, seed, budget):
    world = World(seed)
    winner, everyone = run_method("evolution", world, budget, seed)
    agents = [{
        "n": a.number, "parent": a.parent and a.parent.number, "born": a.born, "died": a.died, "fate": a.fate,
        "jobs": a.jobs, "correct": a.correct, "cost": world.cost(a.genome) / PICO,
        "genes": vars(a.genome), "winner": a.genome == winner,
    } for a in everyone]
    cost, passed = judge(world, winner)
    if winner == START:
        verdict = "No agent was shown to match the starting agent, so this run saved nothing."
    elif passed:
        verdict = f"The winner costs {cost / world.cost(START):.0%} of the starting agent and passes on unseen invoices."
    else:
        verdict = "The winner fails on unseen invoices, so this run saved nothing."
    page = PAGE.read_text(encoding="utf-8").replace("__AGENTS__", json.dumps(agents))
    page = page.replace("__VERDICT__", verdict)
    Path(path).write_text(page, encoding="utf-8")
