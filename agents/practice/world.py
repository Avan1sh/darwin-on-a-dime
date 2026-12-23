"""A made-up world of invoices and models.

Token prices and Lambda prices are real (us-east-1 list prices, December 2026).
Everything else here is INVENTED: how accurate each model is, how many tokens it
uses and how long it takes. Results from this world test the program and the
experiment design. They say nothing about real models.

Money is in whole picodollars: 1 US dollar = 10**12.
"""

import math
import random

PICO = 10**12

# Picodollars per token: (input, output). $0.035 per million tokens is 35,000 each.
TOKEN_PRICE = {
    "nova-micro": (35_000, 140_000),
    "nova-lite": (60_000, 240_000),
    "gpt-oss-20b": (70_000, 300_000),
    "gemma-3-12b": (90_000, 290_000),
    "nova-2-lite": (330_000, 2_750_000),
}
LAMBDA_GB_SECOND = 13_333_400  # Arm
LAMBDA_REQUEST = 200_000
MB_PER_CPU = 1769  # Lambda gives one full CPU at this memory size

PROMPT_TOKENS = {"p1": 700, "p2": 520, "p3": 380, "p4": 260, "p5": 160, "p6": 90}
TIME_LIMIT_S = 6.0  # a slower job counts as wrong; without this the smallest memory always wins

SEARCH = range(0, 40)
CHOOSE = range(40, 1040)  # a race uses the first 360 of these unless told otherwise
UNSEEN = range(2000, 4000)  # far more than the real project will have, to judge fairly


class World:
    """One invented set of model behaviours. A different seed gives a different world."""

    def __init__(self, seed):
        self.seed = seed
        rng = random.Random(f"world-{seed}")
        skill = {"nova-micro": 1.6, "nova-lite": 2.1, "gpt-oss-20b": 2.3,
                 "gemma-3-12b": 2.4, "nova-2-lite": 3.2}
        self.skill = {m: s + rng.gauss(0, 0.4) for m, s in skill.items()}
        # Shorter prompts lose accuracy on average, but each model has its own favourites.
        self.prompt = {(m, p): -0.12 * i + rng.gauss(0, 0.35)
                       for m in skill for i, p in enumerate(PROMPT_TOKENS)}
        self.examples = {(m, n): gain + rng.gauss(0, 0.15)
                         for m in skill for n, gain in ((0, 0.0), (1, 0.4), (3, 0.6))}
        self.trim = {m: rng.gauss(-0.15, 0.25) for m in skill}
        self.check = {m: rng.gauss(0.35, 0.2) for m in skill}
        self._hardness = {}

    def _level(self, g):
        return (self.skill[g.model] + self.prompt[g.model, g.prompt_id]
                + self.examples[g.model, g.examples]
                + (self.trim[g.model] if g.input_mode == "trimmed" else 0)
                + (self.check[g.model] if g.checking_step else 0))

    def _luck(self, *key):
        return random.Random("|".join(map(str, (self.seed, *key)))).gauss(0, 1)

    def run(self, g, invoice):
        """Do one job. Returns (correct, cost). The same job always gives the same result."""
        if invoice not in self._hardness:
            self._hardness[invoice] = 1.2 * self._luck("invoice", invoice)
        noise = 0.8 * self._luck(g.model, g.prompt_id, g.examples, g.input_mode,
                                 g.checking_step, invoice)
        seconds = self.seconds(g)
        correct = self._level(g) + noise > self._hardness[invoice] and seconds <= TIME_LIMIT_S
        return correct, self.cost(g)

    @staticmethod
    def _tokens(g):
        text = 700 if g.input_mode == "full" else 420
        tokens_in = PROMPT_TOKENS[g.prompt_id] + 250 * g.examples + text
        tokens_out = 150
        if g.checking_step:
            tokens_in, tokens_out = 2 * tokens_in + 150, 2 * tokens_out
        return tokens_in, tokens_out

    def seconds(self, g):
        model_wait = 1.2 * (2 if g.checking_step else 1)
        cpu_work = 0.8  # reading the PDF
        return model_wait + cpu_work / min(1.0, g.memory_mb / MB_PER_CPU)

    def cost(self, g):
        """Cost of one job, in whole picodollars."""
        tokens_in, tokens_out = self._tokens(g)
        price_in, price_out = TOKEN_PRICE[g.model]
        model = tokens_in * price_in + tokens_out * price_out
        billed_ms = math.ceil(self.seconds(g) * 1000)
        compute = g.memory_mb * billed_ms * LAMBDA_GB_SECOND // (1024 * 1000)
        return model + compute + LAMBDA_REQUEST

    def unseen_accuracy(self, g):
        return sum(self.run(g, i)[0] for i in UNSEEN) / len(UNSEEN)
