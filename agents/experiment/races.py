"""Race evolution against its two rivals with equal money, many times.

    python -m agents.experiment.races data/table.jsonl --out data/races.jsonl

A race replays recorded jobs, so it costs nothing. Races differ only in their random
choices. `docs/EXPERIMENT.md` says what counts as a win, and was written before any
real result existed.

If a race needs jobs that nobody recorded, they are listed in a file for the next round
of recording. Record them, add the rows to the table and run this again.
"""

import argparse
import json
import random
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from functools import lru_cache, partial
from math import comb
from statistics import mean

from ..evolution.bench import Bench
from ..evolution.choose import CHOOSE, MARGIN, search_and_choose
from ..evolution.genome import GENES, Genome, careful
from ..evolution.prices import PICO
from ..evolution.record import RECORD_AT_MB, NotRecorded, Table
from ..evolution.search import METHODS, SEARCH, fair_reward
from ..invoices.generate import SPLITS

BUDGETS = (0.50, 1.00, 2.00)
RACES = 300
RIVALS = ("early stop", "random")  # the stronger one first
TIE = 0.01  # final costs within 1% of each other count as a tie
FIRST_LOOK = 120  # how many choosing invoices to record before deciding on the rest
TIMED = 20  # invoices to read at each of the other memory sizes
AHEAD = 3  # how many unrecorded candidates a race asks for in one round


class Lab:
    """A source of jobs, and the starting agent measured on it once for everybody."""

    def __init__(self, run, genes=GENES, judge=SPLITS["judge"]):
        self.run, self.genes, self.judge = run, genes, judge
        self.start = careful(genes)
        self.measure = lru_cache(None)(self._measure)

    def _measure(self, genome, invoices):
        jobs = [self.run(genome, invoice) for invoice in invoices]
        return mean(correct for correct, _ in jobs), mean(cost for _, cost in jobs)

    def race(self, method, budget, seed):
        """(winner or None, every agent tried) for one method with one budget in dollars."""
        accuracy, cost = self.measure(self.start, SEARCH)
        start_marks = [self.run(self.start, invoice)[0] for invoice in CHOOSE]
        return search_and_choose(
            METHODS[method], Bench(self.run, self.genes), int(budget * PICO), fair_reward(accuracy, cost),
            start_marks, cost, random.Random(f"{method}-{seed}"),
        )

    def verdict(self, genome):
        """(passed, cost per job after the race) on invoices that no race has used.

        A pick that fails saves nothing, because the starting agent has to stay.
        """
        start_accuracy, start_cost = self.measure(self.start, self.judge)
        accuracy, cost = self.measure(genome, self.judge)
        passed = accuracy >= start_accuracy - MARGIN
        return passed, cost if passed else start_cost


def race_all(lab, budget, seed):
    """One race between all methods, as a row for the results file."""
    row = {"budget": budget, "seed": seed}
    for method in METHODS:
        winner, _ = lab.race(method, budget, seed)
        genome = winner.genome if winner else lab.start
        passed, cost = lab.verdict(genome)
        row[method] = {"genome_id": genome.genome_id, "found": winner is not None, "passed": passed,
                       "share": cost / lab.measure(lab.start, lab.judge)[1]}
    return row


def compare(rows, rival):
    """(wins, losses, ties) for evolution."""
    win = lose = 0
    for row in rows:
        ours, theirs = row["evolution"]["share"], row[rival]["share"]
        win += ours < theirs * (1 - TIE)
        lose += theirs < ours * (1 - TIE)
    return win, lose, len(rows) - win - lose


def sign_test(win, lose):
    """Chance of a split at least this uneven if both methods were equally good."""
    n = win + lose
    tail = sum(comb(n, k) for k in range(max(win, lose), n + 1)) / 2**n if n else 1
    return min(1.0, 2 * tail)


def summary(rows):
    """The same table for a practice run and a real one, as lines of text."""
    for budget in sorted({row["budget"] for row in rows}):
        group = [row for row in rows if row["budget"] == budget]
        yield f"${budget:.2f} per race, {len(group)} races"
        for method in METHODS:
            picks = [row[method] for row in group]
            yield (f"  {method:<11} final cost {mean(p['share'] for p in picks):4.0%} of the starting agent, "
                   f"{mean(not p['passed'] for p in picks):4.0%} of races pick a failure, "
                   f"{mean(not p['found'] for p in picks):4.0%} find nothing")
        for rival in RIVALS:
            win, lose, tie = compare(group, rival)
            yield f"  evolution v {rival:<11} {win} won, {lose} lost, {tie} tied (p = {sign_test(win, lose):.3g})"
        yield ""


@lru_cache(1)
def recorded_lab(path):
    table = Table.load(path)
    lab = Lab(table.run, table.genes)
    lab.sources = table.sources
    return lab


def _try_race(path, job):
    """The row of one race, or the setups it needs first."""
    lab, wanted = recorded_lab(path), []

    def run(genome, invoice):
        try:
            return lab.run(genome, invoice)
        except NotRecorded:
            genome = replace(genome, memory_mb=RECORD_AT_MB)
            if genome not in wanted:
                wanted.append(genome)
            if invoice not in CHOOSE or len(wanted) == AHEAD:
                raise
            # Go on as if it failed, to see which candidates come next.
            return False, lab.run(genome, SEARCH[0])[1]

    try:
        row = race_all(Lab(run, lab.genes), *job)
    except NotRecorded:
        return wanted
    return wanted or row


def jobs_for(genome, table):
    """The jobs to record next for a setup that a race wants to pick."""
    first = CHOOSE[:FIRST_LOOK]
    wanted = CHOOSE if table.has(genome, first[-1]) else first  # most candidates fail early
    if all(table.has(genome, invoice) for invoice in CHOOSE):
        wanted = SPLITS["judge"]
    return [(genome, invoice) for invoice in wanted if not table.has(genome, invoice)]


def price(jobs, table):
    """What these jobs will cost in dollars, going by the same setups on the search invoices."""
    count = Counter(genome for genome, _ in jobs)
    return sum(n * mean(table.run(genome, i)[1] for i in SEARCH) for genome, n in count.items()) / PICO


def warning(sources):
    """A line for the top of a page, if a free model at home stood in for the ones on AWS."""
    rehearsal = [source for source in sources if source.startswith("local ")]
    return f"Rehearsal, not a result. Answers came from: {', '.join(rehearsal)}." if rehearsal else ""


def first_jobs(genes):
    """What to record before the first race: all setups on the search invoices, and the
    starting agent on the choosing and judging invoices too.

    Everything runs at one memory size. One setup also reads a few invoices at the other
    sizes, to time them. See evolution/record.py.
    """
    genomes = [Genome.from_id("nova-micro_p1_0_full_once_2048")]
    for gene, values in genes.items():
        if gene != "memory_mb":
            genomes = [Genome(**{**vars(genome), gene: value}) for genome in genomes for value in values]
    start = replace(careful(genes), memory_mb=RECORD_AT_MB)
    return ([(genome, invoice) for genome in genomes for invoice in SEARCH]
            + [(start, invoice) for invoice in (*CHOOSE, *SPLITS["judge"])]
            + [(replace(genomes[0], memory_mb=memory), invoice)
               for memory in genes["memory_mb"] if memory != RECORD_AT_MB for invoice in SEARCH[:TIMED]])


def write_jobs(path, jobs):
    """One line per job, holding the two fields of KV's Lambda event that say what to run."""
    with open(path, "w", encoding="utf-8") as file:
        for genome, invoice in jobs:
            file.write(json.dumps({"genome": genome.record(), "invoice_index": invoice}) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("table", help="recorded job results, one JSON object per line")
    parser.add_argument("--out", default="data/races.jsonl")
    parser.add_argument("--missing", default="data/missing.jsonl", help="where to list jobs that are not recorded")
    parser.add_argument("--races", type=int, default=RACES)
    parser.add_argument("--budgets", type=float, nargs="+", default=BUDGETS)
    args = parser.parse_args()

    table = Table.load(args.table)
    print(f"Recorded by: {', '.join(table.sources)}\n{warning(table.sources)}\n")
    jobs = [(budget, seed) for budget in args.budgets for seed in range(args.races)]
    with ProcessPoolExecutor() as pool:
        rows = list(pool.map(partial(_try_race, args.table), jobs, chunksize=10))
    stuck = {genome for row in rows if isinstance(row, list) for genome in row}
    if stuck:
        wanted = [job for genome in sorted(stuck, key=lambda g: g.genome_id) for job in jobs_for(genome, table)]
        write_jobs(args.missing, wanted)
        raise SystemExit(f"{len(stuck)} setups need {len(wanted):,} more jobs, listed in {args.missing}. "
                         f"They will cost about ${price(wanted, table):.2f}.")
    with open(args.out, "w", encoding="utf-8") as file:
        file.writelines(json.dumps(row | {"sources": table.sources}) + "\n" for row in rows)
    print("\n".join(summary(rows)))


if __name__ == "__main__":
    main()
