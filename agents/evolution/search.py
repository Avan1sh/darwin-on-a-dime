"""Three ways to spend the same money looking for a cheap agent that still works.

evolve         agents earn, pay, go bankrupt and have children
random_search  try random setups, all on the full set of search invoices
early_stop     try random setups on a few invoices, drop the weak half, repeat

Each one stops when its money is gone and returns every agent that it tried.
`choose.pick_winner` then takes the final decision, in the same way for all three.
"""

from dataclasses import dataclass

from ..invoices.generate import SPLITS
from .genome import Genome, mutate, random_genome

SEARCH = SPLITS["search"]
POPULATION = 16
JOBS_PER_GENERATION = 10  # an agent retires after seeing all search invoices
PARENTS = 5  # only the most profitable agents have children
IMMIGRANTS = 0.1  # share of newborns that are random, to keep variety
STARTING_JOBS = 5  # starting balance, in units of the reward

# A wrong answer costs three times what a right one earns, because someone has to find
# and repair it. Without this, a cheap agent that is mostly wrong never goes bankrupt.
WRONG_PENALTY = 3


@dataclass(eq=False)
class Agent:
    number: int
    genome: Genome
    parent: "Agent | None" = None
    born: int = 0
    balance: int = 0
    jobs: int = 0
    correct: int = 0
    spent: int = 0
    died: int | None = None
    fate: str = "alive"  # alive, bankrupt or retired

    @property
    def agent_id(self):
        return f"a{self.number}"

    @property
    def cost(self):
        """Average cost of one job."""
        return self.spent / self.jobs

    def record(self):
        return self.genome.record(self.parent and self.parent.genome, self.born)

    def add(self, outcomes):
        for outcome in outcomes:
            self.jobs += 1
            self.correct += outcome.correct
            self.spent += outcome.cost
            self.balance = outcome.balance

    def profit(self, reward):
        """Expected profit per job.

        Accuracy is pulled slightly towards 90%, so that 10 right out of 10 is not
        read as a perfect agent.
        """
        if not self.jobs:
            return float("-inf")
        accuracy = (self.correct + 1.8) / (self.jobs + 2)
        return reward * (accuracy - WRONG_PENALTY * (1 - accuracy)) - self.cost


def fair_reward(accuracy, cost):
    """The reward at which an agent with this accuracy and cost per job breaks even."""
    earned = accuracy - WRONG_PENALTY * (1 - accuracy)
    return int(cost / max(earned, 0.2))  # a weak agent would otherwise need an endless reward


def evolve(bench, budget, reward, rng):
    run = bench.open_run(budget, reward, WRONG_PENALTY * reward)
    everyone, tried = [], set()

    def born(parent, generation):
        genome = mutate(parent.genome, rng, bench.genes) if parent else random_genome(rng, bench.genes)
        agent = Agent(len(everyone), _untried(genome, tried, rng, bench.genes), parent, generation, STARTING_JOBS * reward)
        run.open_agent(agent, agent.balance)
        everyone.append(agent)
        return agent

    generation = 0
    living = [born(None, generation) for _ in range(POPULATION)]
    while True:
        orders = [(agent, SEARCH[agent.jobs:agent.jobs + JOBS_PER_GENERATION]) for agent in living]
        for agent, outcomes in zip(living, run.work(orders)):
            agent.add(outcomes)
            if agent.agent_id in run.bankrupt:
                agent.died, agent.fate = generation, "bankrupt"
            elif agent.jobs == len(SEARCH):
                agent.died, agent.fate = generation, "retired"
        if run.stopped:
            return everyone
        # A retired agent has proved itself, so it can still be a parent.
        solvent = [agent for agent in everyone if agent.fate != "bankrupt"]
        parents = sorted(solvent, key=lambda a: a.profit(reward), reverse=True)[:PARENTS]
        living = [agent for agent in living if agent.fate == "alive"]
        generation += 1
        while len(living) < POPULATION:
            has_parent = parents and rng.random() > IMMIGRANTS
            living.append(born(rng.choice(parents) if has_parent else None, generation))


def random_search(bench, budget, reward, rng):
    run = bench.open_run(budget)
    everyone, tried = [], set()
    while not run.stopped:
        _try(run, _strangers(1, everyone, tried, run, budget, rng, bench.genes), SEARCH)
    return everyone


def early_stop(bench, budget, reward, rng):
    run = bench.open_run(budget)
    everyone, tried = [], set()
    while not run.stopped:
        group = _strangers(POPULATION, everyone, tried, run, budget, rng, bench.genes)
        for start, stop in ((0, 10), (10, 20), (20, 40)):
            _try(run, group, SEARCH[start:stop])
            group = sorted(group, key=lambda a: a.profit(reward), reverse=True)[:len(group) // 2]
    return everyone


METHODS = {"evolution": evolve, "random": random_search, "early stop": early_stop}


def _untried(genome, tried, rng, genes):
    """Change `genome` until it is new, because testing a setup twice wastes money."""
    for _ in range(50):
        if genome not in tried:
            break
        genome = mutate(genome, rng, genes)
    tried.add(genome)
    return genome


def _strangers(count, everyone, tried, run, budget, rng, genes):
    """New random agents. They can spend all the money, so they never go bankrupt."""
    group = []
    for _ in range(count):
        agent = Agent(len(everyone), _untried(random_genome(rng, genes), tried, rng, genes))
        run.open_agent(agent, budget)
        everyone.append(agent)
        group.append(agent)
    return group


def _try(run, group, invoices):
    for agent, outcomes in zip(group, run.work([(agent, invoices) for agent in group])):
        agent.add(outcomes)
