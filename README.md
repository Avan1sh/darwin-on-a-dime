# Darwin on a Dime

AI agents that pay their own AWS bills, go bankrupt when they waste money, and evolve to get cheaper.

Each agent reads invoices and is charged the real AWS price for every model call and every second of compute. Wasteful agents run out of money. Survivors have children with one small change: a different model, a shorter prompt, less memory or fewer steps.

**The question:** does evolution find a cheap, accurate agent with less spending than random search does?

**Status:** the agent, evolution, ledger and experiment code are written and tested without AWS, and a [practice race](agents/README.md) runs on invented models. There are no real results yet.

## Team

| Person | Owns | Folders |
| --- | --- | --- |
| Avanish ([@Avan1sh](https://github.com/Avan1sh)) | Agents, invoices, scoring, evolution, statistics | `agents/`, `data/` |
| KV | AWS setup, metered model calls, ledger, runs, dashboard | `cloud/`, `dashboard/` |
| Both | Shared data formats, report | `contracts/`, `docs/` |

## Where to start

1. Read the [build plan](docs/PLAN.md), then [PROGRESS.md](PROGRESS.md) for who is doing what now.
2. Agree the draft [shared formats](contracts/README.md). The two halves of the project meet only there.
3. Follow the week 1 tasks in the plan.

## Working rules

- Work on a branch and open a pull request. The other person reviews it.
- Changes to `contracts/` need approval from both people.
- This repository is public. Never commit AWS keys, account numbers or real invoices.
