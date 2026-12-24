import unittest

from agents.evolution.genome import START, Genome
from agents.evolution.prices import PICO
from agents.practice.race import practice_lab, race
from agents.practice.world import World


class PracticeTests(unittest.TestCase):
    def test_cost_matches_a_hand_calculation(self):
        g = Genome("nova-micro", "p6", 0, "trimmed", False, 512)
        # 285 tokens in, 107 out; 3.965 s (rounded up to the ms) at 0.5 GB on Arm
        model = 285 * 0.035e-6 + 107 * 0.14e-6
        compute = 0.5 * 3.965 * 0.0000133334
        self.assertAlmostEqual(World(0).cost(g) / PICO, model + compute + 0.0000002, places=9)

    def test_the_same_seed_gives_the_same_race(self):
        self.assertEqual(race((0.25, 7)), race((0.25, 7)))

    def test_a_failed_pick_saves_nothing(self):
        too_slow = Genome("nova-micro", "p6", 0, "full", True, 256)
        self.assertEqual(practice_lab(0).verdict(too_slow), (False, World(0).cost(START)))


if __name__ == "__main__":
    unittest.main()
