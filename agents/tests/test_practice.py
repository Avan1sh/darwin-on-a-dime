import random
import unittest
from statistics import mean

from agents.practice.genome import START, Genome, mutate, random_genome
from agents.practice.race import judge, race, sign_test
from agents.practice.search import Lab, OutOfMoney, evolve
from agents.practice.world import PICO, World


class PracticeTests(unittest.TestCase):
    def test_cost_matches_a_hand_calculation(self):
        g = Genome("nova-micro", "p6", 0, "trimmed", False, 512)
        # 510 tokens in, 150 out; 3.965 s (rounded up to the ms) at 0.5 GB on Arm
        model = 510 * 0.035e-6 + 150 * 0.14e-6
        compute = 0.5 * 3.965 * 0.0000133334
        self.assertAlmostEqual(World(0).cost(g) / PICO, model + compute + 0.0000002, places=9)

    def test_a_child_differs_by_one_or_two_genes(self):
        rng = random.Random(1)
        for _ in range(200):
            parent = random_genome(rng)
            child = mutate(parent, rng)
            changed = sum(a != b for a, b in zip(vars(parent).values(), vars(child).values()))
            self.assertIn(changed, (1, 2))

    def test_money_cannot_be_overspent(self):
        world = World(0)
        lab = Lab(world, world.cost(START) * 3 + 1, choosing=60)
        for invoice in range(3):
            lab.job(START, invoice)
        with self.assertRaises(OutOfMoney):
            lab.job(START, 3)
        self.assertEqual(lab.left, 1)

    def test_a_repeated_job_is_free_and_identical(self):
        lab = Lab(World(0), PICO, choosing=60)
        first, left = lab.job(START, 0), lab.left
        self.assertEqual(lab.job(START, 0), first)
        self.assertEqual(lab.left, left)

    def test_the_same_seed_gives_the_same_race(self):
        self.assertEqual(race(0.25, 60, 7), race(0.25, 60, 7))

    def test_bankrupt_agents_have_no_later_children(self):
        _, agents = evolve(World(3), PICO, random.Random(3))
        bankrupt = {a.number: a for a in agents if a.fate == "bankrupt"}
        self.assertTrue(bankrupt)
        self.assertTrue(all(a.balance < 0 for a in bankrupt.values()))
        for child in agents:
            if child.parent in bankrupt:
                self.assertLessEqual(child.born, bankrupt[child.parent].died)

    def test_selection_makes_later_agents_more_profitable(self):
        improved = 0
        for seed in range(20):
            _, agents = evolve(World(seed), PICO, random.Random(seed))
            worked = [a for a in agents if a.jobs >= 5]
            middle = max(a.born for a in worked) / 2
            first = mean(a.profit / a.jobs for a in worked if a.born == 0)
            later = mean(a.profit / a.jobs for a in worked if a.born > middle)
            improved += later > first
        self.assertGreaterEqual(improved, 18)

    def test_a_failed_pick_saves_nothing(self):
        world = World(0)
        too_slow = Genome("nova-micro", "p6", 0, "full", True, 256)
        self.assertEqual(judge(world, too_slow), (world.cost(START), False))

    def test_sign_test(self):
        self.assertAlmostEqual(sign_test(5, 0), 0.0625)
        self.assertEqual(sign_test(10, 10), 1.0)


if __name__ == "__main__":
    unittest.main()
