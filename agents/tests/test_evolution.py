import json
import random
import unittest
from collections import Counter
from pathlib import Path
from statistics import mean

from agents.evolution.bench import Bench
from agents.evolution.choose import CHOOSE, compare, pick_winner, search_and_choose
from agents.evolution.genome import GENES, START, Genome, mutate, random_genome
from agents.evolution.prices import PICO, job_cost
from agents.evolution.record import RECORD_AT_MB, NotRecorded, Table, run_job
from agents.evolution.search import METHODS, SEARCH, WRONG_PENALTY, Agent, evolve, fair_reward
from agents.invoices.generate import make_invoice
from agents.practice.world import World

CHEAP = Genome("nova-micro", "p6", 0, "trimmed", False, 512)
CONTRACTS = Path(__file__).parents[2] / "contracts"


def practice_run(seed, budget=PICO):
    world = World(seed)
    accuracy = mean(world.run(START, i)[0] for i in SEARCH)
    reward = fair_reward(accuracy, world.cost(START))
    return evolve(Bench(world.run), budget, reward, random.Random(seed)), reward


class GenomeTests(unittest.TestCase):
    def test_the_id_holds_every_gene(self):
        rng = random.Random(0)
        for _ in range(200):
            genome = random_genome(rng)
            self.assertEqual(Genome.from_id(genome.genome_id), genome)

    def test_the_record_follows_the_contract(self):
        schema = json.loads((CONTRACTS / "genome.schema.json").read_text())
        record = CHEAP.record(parent=START, generation=2)
        self.assertEqual(set(record), set(schema["required"]))
        self.assertEqual(record["parent_ids"], [START.genome_id])
        self.assertLessEqual(record["max_output_tokens"], schema["properties"]["max_output_tokens"]["maximum"])
        for gene, rule in schema["properties"].items():
            if "enum" in rule:
                self.assertEqual(set(GENES[gene]), set(rule["enum"]), gene)

    def test_a_child_differs_by_one_or_two_genes(self):
        rng = random.Random(1)
        for _ in range(200):
            parent = random_genome(rng)
            child = mutate(parent, rng)
            changed = sum(getattr(parent, gene) != getattr(child, gene) for gene in GENES)
            self.assertIn(changed, (1, 2))


class MoneyTests(unittest.TestCase):
    def test_earning_and_paying(self):
        run = Bench(lambda genome, invoice: (invoice == 0, 10)).open_run(1000, reward=7, penalty=20)
        agent = Agent(0, CHEAP)
        run.open_agent(agent, 100)
        [outcomes] = run.work([(agent, [0, 1])])
        self.assertEqual([o.balance for o in outcomes], [97, 67])
        self.assertEqual(run.unspent, 980)  # rewards and penalties are not real money

    def test_an_agent_that_cannot_pay_goes_bankrupt_and_the_others_carry_on(self):
        run = Bench(lambda genome, invoice: (False, 10)).open_run(1000)
        poor, rich = Agent(0, CHEAP), Agent(1, CHEAP)
        run.open_agent(poor, 25)
        run.open_agent(rich, 500)
        done = run.work([(poor, range(5)), (rich, range(5))])
        self.assertEqual([len(d) for d in done], [2, 5])
        self.assertEqual(run.bankrupt, {"a0"})
        self.assertFalse(run.stopped)

    def test_a_run_never_overspends_and_blames_no_agent(self):
        run = Bench(lambda genome, invoice: (True, 10)).open_run(35)
        agent = Agent(0, CHEAP)
        run.open_agent(agent, 5)
        run.balances["a0"] = 1000
        [outcomes] = run.work([(agent, range(9))])
        self.assertEqual((len(outcomes), run.unspent, run.stopped), (3, 5, True))
        self.assertEqual(run.bankrupt, set())

    def test_no_method_spends_more_than_its_budget(self):
        budget = PICO // 4
        for name, method in METHODS.items():
            world, paid = World(1), []

            def job(genome, invoice):
                result = world.run(genome, invoice)
                paid.append(result[1])
                return result

            marks = [world.run(START, i)[0] for i in CHOOSE]
            search_and_choose(method, Bench(job), budget, world.cost(START), marks,
                              world.cost(START), random.Random(1))
            # The bench asks for the price first, so each of the two runs may see one job too many.
            self.assertLessEqual(sum(paid) - 2 * max(paid), budget, name)


class EvolutionTests(unittest.TestCase):
    def test_cheap_agents_that_are_mostly_wrong_go_bankrupt(self):
        for right_in_ten in (0, 3, 6):
            job = lambda genome, invoice: (invoice % 10 < right_in_ten, 1)
            agents = evolve(Bench(job), 2000, 1000, random.Random(0))
            self.assertTrue(all(a.fate == "bankrupt" for a in agents if a.jobs == 40 or a.died == 3))
            self.assertIn("bankrupt", {a.fate for a in agents})

    def test_the_bankrupt_have_no_later_children(self):
        agents, _ = practice_run(3)
        self.assertIn("bankrupt", {a.fate for a in agents})
        for child in agents:
            if child.parent and child.parent.fate == "bankrupt":
                self.assertLessEqual(child.born, child.parent.died)

    def test_no_setup_is_paid_for_twice(self):
        agents, _ = practice_run(4)
        self.assertEqual(max(Counter(a.genome for a in agents).values()), 1)

    def test_selection_makes_later_agents_more_profitable(self):
        improved = 0
        for seed in range(20):
            agents, reward = practice_run(seed)
            worked = [a for a in agents if a.jobs >= 5]
            middle = max(a.born for a in worked) / 2
            first = mean(a.profit(reward) for a in worked if a.born == 0)
            later = mean(a.profit(reward) for a in worked if a.born > middle)
            improved += later > first
        self.assertGreaterEqual(improved, 15)  # without selection, this happens 1 time in 50

    def test_the_starting_agent_breaks_even(self):
        reward = fair_reward(0.95, 1_000_000)
        earned = 0.95 * reward - 0.05 * WRONG_PENALTY * reward
        self.assertAlmostEqual(earned / 1_000_000, 1, places=4)


class ChoosingTests(unittest.TestCase):
    """The starting agent is right on 95% of the choosing invoices and costs 100."""

    start = [i % 20 != 0 for i in CHOOSE]

    def pick(self, *candidates, money=10**9):
        """Each candidate is (cost, function that says if an invoice is read correctly)."""
        genomes = [Genome(model, "p6", 0, "full", False, 512) for model in GENES["model"]]
        known = dict(zip(genomes, candidates))
        agents = []
        for number, (genome, (cost, _)) in enumerate(known.items()):
            agents.append(Agent(number, genome, jobs=40, correct=40, spent=40 * cost))
        bench = Bench(lambda genome, i: (known[genome][1](i), known[genome][0]))
        winner = pick_winner(bench, money, agents, 1000, self.start, 100)
        return winner and winner.cost

    def test_the_cheapest_agent_that_matches_wins(self):
        same = lambda i: i % 20 != 0
        self.assertEqual(self.pick((50, same), (20, same), (10, lambda i: i % 4 != 0)), 20)

    def test_a_lucky_search_does_not_help_a_weak_agent(self):
        self.assertIsNone(self.pick((10, lambda i: i % 8 != 0)))

    def test_looking_just_good_enough_is_not_enough(self):
        # 2 points below the starting agent here, so on new invoices it fails half the time.
        self.assertIsNone(self.pick((10, lambda i: i % 20 != 0 and i % 50 != 1)))

    def test_running_out_of_money_never_lets_an_agent_pass(self):
        self.assertIsNone(self.pick((10, lambda i: True), money=3590))
        self.assertEqual(self.pick((10, lambda i: True), money=3600), 10)

    def test_only_disagreements_count(self):
        gap, error = compare([True, True, False, False], [True, False, True, False])
        self.assertEqual(gap, 0)
        self.assertAlmostEqual(error, 3**0.5 / 4)


class RecordTests(unittest.TestCase):
    @staticmethod
    def perfect_model(record, used):
        """Knows the right answer to every invoice, and always uses 100 and 20 tokens."""
        answers = {}
        for index in range(3):
            invoice, row = make_invoice(index)
            answers[invoice["text"]] = json.dumps(row["answer"])

        def call_model(prompt):
            used.update({"in": 100, "out": 20})
            return next(answer for text, answer in answers.items() if text in prompt)
        return call_model

    def test_the_real_agent_runs_and_is_scored(self):
        row = run_job(replace_genes(input_mode="full"), 0, self.perfect_model)
        schema = json.loads((CONTRACTS / "job_result.schema.json").read_text())
        self.assertEqual(set(row), set(schema["required"]))
        self.assertTrue(row["correct"])
        self.assertEqual((row["input_tokens"], row["output_tokens"], row["error"]), (100, 20, None))

    def test_a_recorded_job_replays_at_every_memory_size(self):
        fast = replace_genes(memory_mb=RECORD_AT_MB)
        slow = replace_genes(memory_mb=512)
        rows = [self.row(fast, 0, 1000), self.row(slow, 0, 1700), self.row(fast, 1, 2000), self.row(fast, 2, 5500)]
        table = Table(json.loads(json.dumps(rows)))
        self.assertEqual(table.run(slow, 0), (True, job_cost("nova-micro", 100, 20, 512, 1700)))
        self.assertEqual(table.run(slow, 1), (True, job_cost("nova-micro", 100, 20, 512, 2700)))
        self.assertTrue(table.run(fast, 2)[0])
        self.assertFalse(table.run(slow, 2)[0])  # 6.2 seconds is over the limit

    def test_a_missing_job_is_an_error_and_not_a_wrong_answer(self):
        with self.assertRaises(NotRecorded):
            Table([self.row(replace_genes(memory_mb=RECORD_AT_MB), 0, 1000)]).run(CHEAP, 1)

    def test_a_job_that_aws_failed_counts_as_missing(self):
        fast = replace_genes(memory_mb=RECORD_AT_MB)
        table = Table([self.row(fast, 0, 1000), self.row(fast, 1, 1000) | {"error": "model_error", "correct": False}])
        self.assertTrue(table.has(fast, 0))
        self.assertFalse(table.has(fast, 1))

    def test_a_race_only_uses_genes_that_were_recorded(self):
        rows = [self.row(replace_genes(memory_mb=mb, prompt_id=p), 0, 1000) for mb in (RECORD_AT_MB, 512) for p in ("p2", "p6")]
        genes = Table(rows).genes
        self.assertEqual((genes["model"], genes["prompt_id"], genes["memory_mb"]), (("nova-micro",), ("p2", "p6"), (512, 2048)))

    @staticmethod
    def row(genome, index, billed_ms):
        return {"run_id": "test", "genome_id": genome.genome_id, "invoice_id": f"inv-{index:04d}", "correct": True,
                "input_tokens": 100, "output_tokens": 20, "billed_ms": billed_ms, "error": None}


def replace_genes(**genes):
    return Genome(**{**vars(CHEAP), **genes})


if __name__ == "__main__":
    unittest.main()
