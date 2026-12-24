import json
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from agents.evolution.choose import CHOOSE
from agents.evolution.genome import GENES, START, Genome
from agents.evolution.record import RECORD_AT_MB, Table
from agents.evolution.search import SEARCH
from agents.experiment import final, plan, races, record_local, report, tree
from agents.invoices.generate import SPLITS

FAST = Genome("nova-micro", "p2", 0, "full", False, RECORD_AT_MB)


def row(genome, invoice, correct=True, tokens=100, ms=1000, run_id="test"):
    return {"run_id": run_id, "agent_id": "a", "genome_id": genome.genome_id, "invoice_id": f"inv-{invoice:04d}",
            "correct": correct, "input_tokens": tokens, "output_tokens": 20, "billed_ms": ms, "error": None}


def run(module, *args):
    """What a command prints."""
    with patch("sys.argv", ["test", *map(str, args)]), redirect_stdout(StringIO()) as printed:
        module.main()
    return printed.getvalue()


class RaceTests(unittest.TestCase):
    def test_a_win_needs_more_than_the_tie_margin(self):
        shares = [(0.50, 0.60), (0.60, 0.50), (0.500, 0.503)]
        rows = [{"evolution": {"share": ours}, "random": {"share": theirs}} for ours, theirs in shares]
        self.assertEqual(races.compare(rows, "random"), (1, 1, 1))

    def test_sign_test(self):
        self.assertAlmostEqual(races.sign_test(5, 0), 0.0625)
        self.assertEqual(races.sign_test(10, 10), 1.0)
        self.assertEqual(races.sign_test(0, 0), 1.0)

    def test_the_judging_invoices_are_used_for_nothing_else(self):
        self.assertFalse(set(SPLITS["judge"]) & {*SEARCH, *CHOOSE, *SPLITS["unseen"]})

    def test_recording_goes_in_three_rounds(self):
        rows = [row(FAST, i) for i in SEARCH]
        first = races.jobs_for(FAST, Table(rows))
        self.assertEqual([i for _, i in first], list(CHOOSE[:races.FIRST_LOOK]))
        rows += [row(*job) for job in first]
        second = races.jobs_for(FAST, Table(rows))
        self.assertEqual([i for _, i in second], list(CHOOSE[races.FIRST_LOOK:]))
        rows += [row(*job) for job in second]
        third = races.jobs_for(FAST, Table(rows))
        self.assertEqual([i for _, i in third], list(SPLITS["judge"]))
        self.assertEqual(races.jobs_for(FAST, Table(rows + [row(*job) for job in third])), [])


class WholeExperimentTests(unittest.TestCase):
    """Every command in order, with a made-up model that reads better from longer prompts."""

    @staticmethod
    def answer(genome, invoice, ms):
        level = int(genome.prompt_id[1]) - genome.examples - 2 * genome.checking_step
        correct = (invoice * 7919) % 100 >= 3 + 4 * max(0, level)
        tokens = 1400 - 100 * int(genome.prompt_id[1]) + 200 * genome.examples
        return row(genome, invoice, correct, tokens * (1 + genome.checking_step), ms, "local toy as nova-micro")

    def test_from_the_first_job_list_to_the_report(self):
        with tempfile.TemporaryDirectory() as folder:
            jobs, table, results, page = (Path(folder, name) for name in ("jobs", "table", "races", "page.html"))
            run(plan, "--out", jobs, "--model", "nova-micro", "--examples", 0, 1, "--input_mode", "full")
            for _ in range(6):
                with open(table, "a") as file:
                    for job in map(json.loads, jobs.read_text().splitlines()):
                        genome = Genome.from_id(job["genome"]["genome_id"])
                        file.write(json.dumps(self.answer(genome, job["invoice_index"], 1000 + 200_000 // genome.memory_mb)) + "\n")
                try:
                    said = run(races, table, "--out", results, "--missing", jobs, "--races", 5, "--budgets", 0.05, 0.1)
                    break
                except SystemExit as stop:
                    self.assertIn("more jobs", str(stop))
            else:
                self.fail("the races kept asking for more jobs")
            self.assertIn("$0.10 per race, 5 races", said)
            self.assertIn("Rehearsal, not a result", said)
            self.assertEqual(Table.load(table).genes["memory_mb"], GENES["memory_mb"])
            run(report, results, "--out", page)
            self.assertIn("Rehearsal, not a result", page.read_text())
            self.assertNotIn("__", page.read_text())
            run(tree, table, "--out", page, "--budget", 0.1)
            self.assertIn("Rehearsal, not a result", page.read_text())

    def test_recording_goes_on_where_it_stopped(self):
        with tempfile.TemporaryDirectory() as folder:
            jobs, table = Path(folder, "jobs"), Path(folder, "table")
            races.write_jobs(jobs, [(FAST, 0), (FAST, 1), (Genome("nova-lite", "p2", 0, "full", False, RECORD_AT_MB), 0)])
            table.write_text(json.dumps(row(FAST, 0)) + "\n")
            with patch.object(record_local, "record", lambda genome, invoice, url, model: row(genome, invoice)):
                said = run(record_local, jobs, "--out", table, "--plays", "nova-micro", "--model", "toy")
            self.assertIn("1 jobs to do", said)
            self.assertEqual([json.loads(line)["invoice_id"] for line in table.read_text().splitlines()], ["inv-0000", "inv-0001"])

    def test_a_local_row_follows_the_contract_and_names_the_local_model(self):
        def make_call_model(url, model, max_tokens, used):
            def call_model(prompt):
                used.update({"in": 100, "out": 20})
                return "{}"
            return call_model
        with patch.object(record_local, "make_call_model", make_call_model):
            made = record_local.record(FAST, 0, "url", "toy")
        schema = json.loads((Path(__file__).parents[2] / "contracts" / "job_result.schema.json").read_text())
        self.assertEqual(set(made), set(schema["required"]))
        self.assertEqual((made["run_id"], made["billed_ms"]), ("local toy as nova-micro", 540))


class ReportTests(unittest.TestCase):
    @staticmethod
    def rows(wins, losses, budget):
        for number in range(wins + losses):
            ours, theirs = (0.2, 0.4) if number < wins else (0.4, 0.2)
            pick = lambda share: {"genome_id": "x", "share": share, "passed": True, "found": True}
            yield {"budget": budget, "evolution": pick(ours), "early stop": pick(theirs), "random": pick(0.3)}

    def test_the_success_rule_needs_two_budgets(self):
        once = [*self.rows(20, 2, 0.5), *self.rows(12, 10, 1.0)]
        self.assertIn("is not met", report.verdict(report.analyse(once)))
        twice = once + list(self.rows(20, 2, 2.0))
        self.assertIn("is met", report.verdict(report.analyse(twice)))

    def test_losing_clearly_is_not_a_win(self):
        self.assertIn("is not met", report.verdict(report.analyse([*self.rows(2, 20, 0.5), *self.rows(2, 20, 1.0)])))


class FinalTests(unittest.TestCase):
    winner = Genome("nova-micro", "p6", 0, "full", False, 512)

    def test_it(self):
        def jobs(wrong):
            rows = [row(START, i, i % 20 != 0) for i in final.UNSEEN]
            rows += [row(self.winner, i, i % 20 != 0 and i % 1000 >= wrong) for i in final.UNSEEN]
            with tempfile.TemporaryDirectory() as folder:
                Path(folder, "rows").write_text("\n".join(map(json.dumps, rows)))
                return final.load(Path(folder, "rows"))

        same = final.final_test(jobs(0), self.winner.genome_id, START.genome_id)
        self.assertTrue(same["passed"])
        self.assertAlmostEqual(same["accuracy"], 0.95)
        self.assertGreater(same["saving"], 0.5)
        # 1.7 points worse looks good enough, but the true gap could well be over 2 points.
        self.assertFalse(final.final_test(jobs(18), self.winner.genome_id, START.genome_id)["passed"])
        with self.assertRaisesRegex(SystemExit, "no result for 1000 invoices"):
            final.final_test(jobs(0), "nova-micro_p5_0_full_once_512", START.genome_id)


if __name__ == "__main__":
    unittest.main()
