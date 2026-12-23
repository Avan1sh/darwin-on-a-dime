"""Three ways to spend the same money looking for a cheap agent that still works.

evolve         agents earn, pay, go bankrupt and have children
random_search  try random setups, all on the full set of search invoices
early_stop     try random setups on a few invoices, drop the weak half, repeat
"""

from dataclasses import dataclass, field

from .genome import START, mutate, random_genome
from .world import CHOOSE, SEARCH

POPULATION = 16
JOBS_PER_GENERATION = 10  # an agent retires after seeing all 40 search invoices
WRONG_PENALTY = 3  # a wrong answer costs three times what a right one earns
STARTING_JOBS = 5  # starting balance, in units of the reward
ACCURACY_MARGIN = 0.02  # how far below the starting agent still passes
CHOOSING_SHARE = 0.25  # part of the money kept back to pick the winner
IMMIGRANTS = 0.1  # share of newborns that are random, to keep variety


class OutOfMoney(Exception):
    pass


class Lab:
    """Runs jobs, charges for them, and remembers what was learned."""

    def __init__(self, world, budget, choosing):
        self.world, self.left = world, budget
        self.choosing = choosing  # how many fresh invoices the final choice may use
        self.seen = {}  # genome -> {invoice: correct}

    def job(self, genome, invoice):
        """Run one job. Raises OutOfMoney before spending more than is left."""
        known = self.seen.setdefault(genome, {})
        cost = self.world.cost(genome)
        if invoice not in known:
            if cost > self.left:
                raise OutOfMoney
            self.left -= cost
            known[invoice] = self.world.run(genome, invoice)[0]
        return known[invoice], cost


@dataclass
class Agent:
    number: int
    genome: object
    parent: int | None
    born: int
    balance: int
    jobs: int = 0
    correct: int = 0
    died: int | None = None
    fate: str = "alive"  # alive, bankrupt or retired
    profit: int = field(default=0)


def start_accuracy(world, invoices):
    """The starting agent's score. Every method gets this for free."""
    return sum(world.run(START, i)[0] for i in invoices) / len(invoices)


def reward_for(world):
    """The reward that makes the starting agent roughly break even."""
    accuracy = start_accuracy(world, SEARCH)
    per_job = accuracy - WRONG_PENALTY * (1 - accuracy)
    return int(world.cost(START) / max(per_job, 0.2))


def evolve(world, budget, rng, choosing=360):
    """Returns (winner, every agent that lived)."""
    lab = Lab(world, budget, choosing)
    keep_back = int(budget * CHOOSING_SHARE)
    lab.left -= keep_back
    reward = reward_for(world)
    everyone = []

    def born(genome, parent, generation):
        agent = Agent(len(everyone), genome, parent, generation, STARTING_JOBS * reward)
        everyone.append(agent)
        return agent

    living = [born(random_genome(rng), None, 0) for _ in range(POPULATION)]
    generation = 0
    try:
        while True:
            for agent in living:
                for invoice in SEARCH[agent.jobs:agent.jobs + JOBS_PER_GENERATION]:
                    correct, cost = lab.job(agent.genome, invoice)
                    agent.jobs += 1
                    agent.correct += correct
                    change = (reward if correct else -WRONG_PENALTY * reward) - cost
                    agent.balance += change
                    agent.profit += change
                    if agent.balance < 0:
                        agent.died, agent.fate = generation, "bankrupt"
                        break
                if agent.fate == "alive" and agent.jobs == len(SEARCH):
                    agent.died, agent.fate = generation, "retired"
            # Parents are the richest per job, including those that have just retired.
            parents = [a for a in everyone if a.fate != "bankrupt"]
            parents.sort(key=lambda a: a.profit / a.jobs, reverse=True)
            living = [a for a in living if a.fate == "alive"]
            generation += 1
            while len(living) < POPULATION:
                child, parent = random_genome(rng), None
                if parents and rng.random() > IMMIGRANTS:
                    parent = rng.choice(parents[:5])
                    child = mutate(parent.genome, rng)
                for _ in range(50):
                    if child not in lab.seen:
                        break
                    child = mutate(child, rng)  # never pay to test the same setup twice
                living.append(born(child, parent.number if parent else None, generation))
    except OutOfMoney:
        pass
    lab.left += keep_back
    return pick_winner(lab), everyone


def random_search(world, budget, rng, choosing=360):
    lab = Lab(world, budget, choosing)
    keep_back = int(budget * CHOOSING_SHARE)
    lab.left -= keep_back
    try:
        while True:
            genome = random_genome(rng)
            for invoice in SEARCH:
                lab.job(genome, invoice)
    except OutOfMoney:
        pass
    lab.left += keep_back
    return pick_winner(lab)


def early_stop(world, budget, rng, choosing=360):
    lab = Lab(world, budget, choosing)
    keep_back = int(budget * CHOOSING_SHARE)
    lab.left -= keep_back
    reward = reward_for(world)
    try:
        while True:
            group = list(dict.fromkeys(random_genome(rng) for _ in range(POPULATION)))
            for start, stop in ((0, 10), (10, 20), (20, 40)):
                for genome in group:
                    for invoice in SEARCH[start:stop]:
                        lab.job(genome, invoice)
                group.sort(key=lambda g: profit_per_job(lab, g, reward), reverse=True)
                group = group[:max(1, len(group) // 2)]
    except OutOfMoney:
        pass
    lab.left += keep_back
    return pick_winner(lab)


def profit_per_job(lab, genome, reward):
    """Smoothed, so that 10 right out of 10 is not read as a perfect agent."""
    known = lab.seen[genome]
    accuracy = (sum(known.values()) + 1.8) / (len(known) + 2)
    return reward * (accuracy - WRONG_PENALTY * (1 - accuracy)) - lab.world.cost(genome)


def pick_winner(lab):
    """The same final step for every method: test the best candidates on fresh invoices.

    The cheapest candidate that matches the starting agent wins. If none does, the
    method keeps the starting agent and has saved nothing.
    """
    world = lab.world
    invoices = [*SEARCH, *CHOOSE[:lab.choosing]]
    bar = start_accuracy(world, invoices) - ACCURACY_MARGIN
    reward = reward_for(world)
    tested = [g for g, known in lab.seen.items() if len(known) >= 10]
    tested.sort(key=lambda g: profit_per_job(lab, g, reward), reverse=True)
    passed = []
    try:
        for genome in tested:
            if passed and world.cost(genome) >= min(map(world.cost, passed)):
                continue  # could not beat the current winner
            allowed_wrong = len(invoices) * (1 - bar)
            wrong = sum(not ok for ok in lab.seen[genome].values())
            for invoice in invoices:
                if wrong > allowed_wrong:
                    break
                if invoice not in lab.seen[genome]:
                    wrong += not lab.job(genome, invoice)[0]
            if wrong <= allowed_wrong:
                passed.append(genome)
    except OutOfMoney:
        pass
    return min(passed, key=world.cost, default=START)
