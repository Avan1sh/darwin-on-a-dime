"""Turn race results into one web page with the graphs and tables for the report.

    python -m agents.experiment.report data/races.jsonl --out report.html

The page needs nothing else, so it can be opened, printed or sent as it is.
"""

import argparse
import html
import json
import random
from collections import Counter
from pathlib import Path
from statistics import mean

from .races import RIVALS, compare, sign_test, warning

PAGE = Path(__file__).with_name("report.html")
NAMES = {"evolution": "Evolution", "early stop": "Early stopping", "random": "Random search"}
ALPHA, BUDGETS_NEEDED = 0.05, 2  # the success rule in docs/EXPERIMENT.md


def average(shares, rng, draws=1000):
    """(mean, low, high): the mean and the range that holds 95% of resampled means."""
    means = sorted(mean(rng.choices(shares, k=len(shares))) for _ in range(draws))
    return mean(shares), means[int(0.025 * draws)], means[int(0.975 * draws) - 1]


def analyse(rows):
    """Everything on the page, as plain numbers."""
    rng = random.Random(0)
    budgets = sorted({row["budget"] for row in rows})
    costs, duels = [], []
    for budget in budgets:
        group = [row for row in rows if row["budget"] == budget]
        for method in NAMES:
            picks = [row[method] for row in group]
            chosen = Counter(pick["genome_id"] for pick in picks if pick["found"])
            middle, low, high = average([pick["share"] for pick in picks], rng)
            costs.append({"budget": budget, "method": method, "share": middle, "low": low, "high": high,
                          "failed": mean(not pick["passed"] for pick in picks),
                          "nothing": mean(not pick["found"] for pick in picks),
                          "favourite": max(chosen.values(), default=0) / len(picks)})
        for rival in RIVALS:
            win, lose, tie = compare(group, rival)
            duels.append({"budget": budget, "rival": rival, "win": win, "tie": tie, "lose": lose,
                          "p": sign_test(win, lose)})
    return {"races": len(rows) // len(budgets), "costs": costs, "duels": duels}


def clear_wins(found, rival):
    return [duel["budget"] for duel in found["duels"]
            if duel["rival"] == rival and duel["win"] > duel["lose"] and duel["p"] < ALPHA]


def verdict(found):
    lines = []
    for rival in RIVALS:
        budgets = clear_wins(found, rival)
        where = "at " + " and ".join(f"${b:.2f}" for b in budgets) if budgets else "at no budget"
        lines.append(f"Evolution clearly beats {NAMES[rival].lower()} {where}.")
    met = len(clear_wins(found, RIVALS[0])) >= BUDGETS_NEEDED
    rule = f"a clear win over {NAMES[RIVALS[0]].lower()} at {BUDGETS_NEEDED} budgets or more"
    return f"The success rule, {rule}, is {'met' if met else 'not met'}. " + " ".join(lines)


def table(header, rows):
    head = "".join(f"<th>{html.escape(cell)}</th>" for cell in header)
    body = "".join("<tr>" + "".join(f"<td>{html.escape(cell)}</td>" for cell in row) + "</tr>" for row in rows)
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def write_report(path, rows, note=""):
    found = analyse(rows)
    parts = {
        "__NOTE__": f'<p class="note">{html.escape(note)}</p>' if note else "",
        "__VERDICT__": html.escape(verdict(found)),
        "__RACES__": f"{found['races']:,}",
        "__COSTS__": table(
            ("Budget", "Method", "Final cost", "95% range", "Picks that failed", "Found nothing", "Most common pick"),
            [(f"${c['budget']:.2f}", NAMES[c["method"]], f"{c['share']:.0%}", f"{c['low']:.0%} to {c['high']:.0%}",
              f"{c['failed']:.0%}", f"{c['nothing']:.0%}", f"{c['favourite']:.0%}") for c in found["costs"]]),
        "__DUELS__": table(
            ("Budget", "Against", "Won", "Tied", "Lost", "p"),
            [(f"${d['budget']:.2f}", NAMES[d["rival"]], str(d["win"]), str(d["tie"]), str(d["lose"]),
              "< 0.001" if d["p"] < 0.001 else f"{d['p']:.3f}") for d in found["duels"]]),
        "__DATA__": json.dumps({**found, "names": NAMES}),
    }
    page = PAGE.read_text(encoding="utf-8")
    for mark, text in parts.items():
        page = page.replace(mark, text)
    Path(path).write_text(page, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("races", help="from agents.experiment.races")
    parser.add_argument("--out", default="report.html")
    args = parser.parse_args()
    with open(args.races, encoding="utf-8") as lines:
        rows = list(map(json.loads, lines))
    write_report(args.out, rows, warning(rows[0]["sources"]))
    print(f"Report written to {args.out}")


if __name__ == "__main__":
    main()
