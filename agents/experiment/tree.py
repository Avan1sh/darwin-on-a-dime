"""Draw one evolution run as a family tree on a self-contained web page.

    python -m agents.experiment.tree data/table.jsonl --out tree.html
"""

import argparse
import html
import json
from pathlib import Path

from ..evolution.prices import PICO
from .races import BUDGETS, recorded_lab, warning

PAGE = Path(__file__).with_name("tree.html")


def write_tree(path, lab, budget, seed, note=""):
    winner, agents = lab.race("evolution", budget, seed)
    if winner is None:
        verdict = "No agent was shown to match the starting agent, so this run saved nothing."
    elif lab.verdict(winner.genome)[0]:
        share = lab.verdict(winner.genome)[1] / lab.measure(lab.start, lab.judge)[1]
        verdict = f"The winner costs {share:.0%} of the starting agent and matches its accuracy on new invoices."
    else:
        verdict = "The winner fails on new invoices, so this run saved nothing."
    save_page(path, agents, winner, f"{note} {verdict}".strip())


def save_page(path, agents, winner, text):
    """`agents` is what `evolve` returns, from a replay or a live run."""
    dots = [{
        "n": a.number, "parent": a.parent and a.parent.number, "born": a.born, "died": a.died, "fate": a.fate,
        "jobs": a.jobs, "correct": a.correct, "cost": a.cost / PICO, "genes": vars(a.genome), "winner": a is winner,
    } for a in agents if a.jobs]
    page = PAGE.read_text(encoding="utf-8").replace("__AGENTS__", json.dumps(dots))
    Path(path).write_text(page.replace("__TEXT__", html.escape(text)), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("table", help="recorded job results, one JSON object per line")
    parser.add_argument("--out", default="tree.html")
    parser.add_argument("--budget", type=float, default=max(BUDGETS))
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()
    lab = recorded_lab(args.table)
    write_tree(args.out, lab, args.budget, args.seed, warning(lab.sources))
    print(f"Family tree written to {args.out}")


if __name__ == "__main__":
    main()
