"""Where jobs are run and paid for, without AWS.

The search methods use only what is in `Run`: `open_agent`, `work`, `stopped` and
`bankrupt`. This version keeps the money in memory, with the same rules as KV's ledger.
A version that talks to AWS can offer the same four, and the search code stays as it is.

`do_job(genome, invoice)` supplies the jobs and returns (correct, cost in picodollars):

    practice.world.World(seed).run     invented models
    record.Table(rows).run             real jobs recorded earlier, replayed for free
"""

from typing import NamedTuple

from .genome import GENES


class Outcome(NamedTuple):
    correct: bool
    cost: int
    balance: int  # what the agent has left


class Bench:
    def __init__(self, do_job, genes=GENES):
        self.do_job = do_job
        self.genes = genes  # what an agent may be made of

    def open_run(self, limit, reward=0, penalty=0):
        return Run(self.do_job, limit, reward, penalty)


class Run:
    """One pot of money that can never be overspent."""

    def __init__(self, do_job, limit, reward, penalty):
        self.do_job = do_job
        self.unspent = limit
        self.reward, self.penalty = reward, penalty
        self.balances = {}
        self.bankrupt = set()
        self.stopped = False

    def open_agent(self, agent, balance):
        if agent.agent_id in self.balances:
            raise ValueError(f"{agent.agent_id} already has an account")
        self.balances[agent.agent_id] = balance

    def work(self, orders):
        """Run a batch of (agent, invoices) and return each agent's outcomes.

        An agent's list ends early if the agent or the run has no money for the next job.
        It is one batch so that a version on AWS can run it in parallel.
        """
        return [self._work(agent, invoices) for agent, invoices in orders]

    def _work(self, agent, invoices):
        done = []
        for invoice in invoices:
            if self.stopped or agent.agent_id in self.bankrupt:
                break
            correct, cost = self.do_job(agent.genome, invoice)
            # The run comes first, so that a run without money bankrupts nobody.
            if cost > self.unspent:
                self.stopped = True
            elif cost > self.balances[agent.agent_id]:
                self.bankrupt.add(agent.agent_id)
            else:
                self.unspent -= cost
                self.balances[agent.agent_id] += (self.reward if correct else -self.penalty) - cost
                done.append(Outcome(correct, cost, self.balances[agent.agent_id]))
        return done
