"""A made-up world of invoices and models.

Token prices and Lambda prices are real (us-east-1 list prices, December 2026).
Prompt lengths are measured on our own prompts and invoices with Gemma's tokenizer, so
they are close but not exact for other models. Everything else here is INVENTED: how
accurate each model is and how long it takes. Results from this world test the program
and the experiment design. They say nothing about real models.

Money is in whole picodollars: 1 US dollar = 10**12.
"""

import math
import random

from ..evolution.prices import job_cost

MB_PER_CPU = 1769  # Lambda gives one full CPU at this memory size

PROMPT_TOKENS = {"p1": 360, "p2": 245, "p3": 145, "p4": 100, "p5": 85, "p6": 40}
EXAMPLE_TOKENS = {0: 0, 1: 275, 3: 875}
INVOICE_TOKENS = {"full": 260, "trimmed": 245}
ANSWER_TOKENS = 107
TIME_LIMIT_S = 6.0  # a slower job counts as wrong; without this the smallest memory always wins

UNSEEN = range(2000, 4000)  # more than the real project has, to judge fairly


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
        question = PROMPT_TOKENS[g.prompt_id] + INVOICE_TOKENS[g.input_mode]
        tokens_in, tokens_out = question + EXAMPLE_TOKENS[g.examples], ANSWER_TOKENS
        if g.checking_step:  # the first answer, but not the examples, goes into the second call
            tokens_in, tokens_out = tokens_in + question + ANSWER_TOKENS, 2 * tokens_out
        return tokens_in, tokens_out

    def seconds(self, g):
        model_wait = 1.2 * (2 if g.checking_step else 1)
        cpu_work = 0.8  # reading the PDF
        return model_wait + cpu_work / min(1.0, g.memory_mb / MB_PER_CPU)

    def cost(self, g):
        """Cost of one job, in whole picodollars."""
        tokens_in, tokens_out = self._tokens(g)
        return job_cost(g.model, tokens_in, tokens_out, g.memory_mb, math.ceil(self.seconds(g) * 1000))

    def unseen_accuracy(self, g):
        return sum(self.run(g, i)[0] for i in UNSEEN) / len(UNSEEN)
