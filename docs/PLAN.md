# Survival of the Cheapest: build plan

23 December 2026 · Avanish and KV

## The project in brief

AI agents read invoices on AWS and pay for every model call and every second of compute from a small balance. Agents that waste money go bankrupt; survivors have children with small changes. The project asks one question: **does evolution find a cheap, accurate agent with less spending than random search does?**

The repository is `darwin-on-a-dime` under GitHub account Avan1sh. Avanish owns the AI agents and KV owns the cloud.

Three results make it a finished project:

1. A graph comparing evolution with random search at equal spending, over enough races to rule out luck.
2. An evolved agent that matches the starting agent’s accuracy on unseen invoices at a lower cost per invoice.
3. A live family tree whose costs agree with the real AWS bill.

The costs are real AWS prices. The earnings are not real income: the reward per correct invoice is a rule you set. Say this openly in the report and the viva.

## How it differs from earlier work

The idea is less new than the original pitch suggests, so claim the narrow part that is yours. Searching for cheaper agent setups is already an active research topic, and one paper already uses AWS Bedrock prices and a random baseline.

| Earlier work | What it already does | What it leaves out |
| --- | --- | --- |
| [LLM Evolution in a Simple Simulated Market](https://arxiv.org/abs/2610.24033) | 20 agents go bankrupt and are replaced by mutated copies, over 25 rounds | Simulated currency, one fixed model, only the system prompt changes |
| [Which Model for Which Role?](https://arxiv.org/pdf/2610.26676) | Finds cheap, accurate model choices using Bedrock prices; compares with random configurations | Only model choice; compute is not in the cost |
| [AgentOpt v0.2](https://arxiv.org/pdf/2612.17228) | Picks a model per role, with a cap on search spending | Does not tune prompts or infrastructure |
| [ARTEMIS](https://arxiv.org/abs/2512.09108) | Evolves prompts, tool descriptions and parameters; cut tokens by 36.9% on one agent | Its headline cost result is in tokens, not a cloud bill |

**Your claim:** the model, prompt, workflow and Lambda memory evolve together, under one metered cost that is checked against the AWS bill, with bankruptcy as the selection rule. I did not find this combination in a search on 24 December 2026. Notes on the closest papers are in docs/RELATED_WORK.md. Read them before the report claims anything new.

The motivation holds up. Bain reports that [77% of finance leaders saw unexpected agentic AI costs](https://www.bain.com/about/media-center/press-releases/2026/77-of-cfos-and-finance-leaders-report-unexpected-agentic-ai-costs-but-only-17-are-highly-concerned-bain-company/). Quote it with its limits: 150 people, all at companies with over $1 billion in revenue, in North America and Europe.

## Who owns what

Each of you can work alone because the two halves meet at three small data formats. Agree them in week 1, and change them only by a pull request that both of you approve.

| Avanish: AI agents | KV: cloud |
| --- | --- |
| Invoice set and correct answers | AWS account, access roles, budget alerts |
| The agent: prompts, examples, optional checking step | Lambda functions that run it at each memory size |
| Scoring | Metered model calls: tokens, time, cost |
| Evolution: selection, mutation, family tree | Ledger: balances, bankruptcy, spending limit |
| Random search and other baselines | Run orchestration and stored results |
| Statistics and graphs | Live dashboard and bill reconciliation |

You share the data formats, the report, the demo and the review of each other’s pull requests.

### The shared formats

| Format | Written by | Fields |
| --- | --- | --- |
| Genome | Avanish | genome id, parent ids, generation, model, prompt id, number of examples, input mode, checking step, output token limit, memory in MB |
| Job result | KV’s runner, using Avanish’s scorer | run, agent, genome and invoice ids; correct or not; input and output tokens; billed milliseconds; error |
| Ledger entry | KV | model cost, compute cost, reward, balance after, alive or bankrupt, price list version |

Store money as whole picodollars (trillionths of a dollar), never as decimals. One Nova Micro input token costs 35,000 picodollars and one millisecond of the smallest Lambda about 3,300, so rounding to cents would lose almost everything.

### The one function between you

Avanish writes `solve(genome, invoice, call_model)`. KV supplies `call_model`, which calls Bedrock, counts tokens and refuses a call the agent cannot afford. Avanish tests with a fake `call_model`, and KV tests with a fake `solve`, so neither waits for the other.

## System design

One generation runs clockwise: genomes go out, invoices are processed and charged, and profits come back to choose the next parents.

```mermaid
flowchart LR
  E["Evolution engine (Avanish)"] -->|genomes| C["Run controller: Step Functions (KV)"]
  C --> R["Agent runner: Lambda, one per memory size (KV)"]
  R -->|reserve, call, settle| L["Metered model calls and ledger (KV)"]
  L --> S["Results store (KV)"]
  S -->|profit per agent| E
  S --> D["Live family tree (KV)"]
```

Avanish · KV\
Evolution engine · Picks parents, mutates genomes, · also runs random search\
genomes\
Run controller (Step Functions) · Starts one batch of invoices per living agent, · stops the run at the spending limit\
Agent runner (Lambda, one per memory size) · Loads the genome and runs solve() from Avanish · on each invoice, then scores the answer\
reserve, call, settle\
Metered model calls and ledger · Bedrock call, token count, balance in DynamoDB; · refuses calls an agent cannot afford\
Results store · Every job and charge, kept so a · race can be replayed for free\
profit per agent\
Live family tree (web page)

### Design choices

- **Agents are records, not servers.** Four Lambda functions, one per memory size, load any genome. A bankrupt agent is marked dead and the ledger refuses its calls. This is simpler than creating and deleting a function per agent.
- **Reserve before paying.** The ledger sets aside the worst-case cost of a call, makes the call, then corrects to the real cost. Two parallel calls cannot overspend one balance.
- **Charge list price for compute.** Lambda’s monthly free tier would otherwise make compute look free and hide the memory trade-off.
- **Set a time limit per job.** Lambda gives a function processing power in proportion to its memory, so less memory is slower but rarely dearer. Without a limit, the smallest size always wins and that gene is pointless. Extract the PDF text inside Lambda and count jobs over 6 seconds as wrong. Adjust the limit after real timings in week 4.
- **Use us-east-1.** The prices in this plan are for that region.

### What can change in a child

| Gene | Starting values |
| --- | --- |
| Model | Nova Micro, Nova Lite, gpt-oss-20b, Gemma 3 12B, Nova 2 Lite |
| Prompt | 6 versions, from detailed to very short |
| Examples in the prompt | 0, 1 or 3 |
| Input | Full text or trimmed text |
| Checking step | Off or on |
| Lambda memory | 256, 512, 1024 or 2048 MB |

That is 1,440 setups. A child changes one gene, or occasionally two.

## Twelve-week plan

The key decision comes at the end of week 4, before any time goes into the dashboard. There is no submission date, so the dates are a suggested pace, not deadlines. They assume a start on Monday 4 January 2027.

| Week | Avanish | KV | Done when |
| --- | --- | --- | --- |
| 1 (4 Jan) | Run the practice race; read the four papers; settle the genome format | AWS account, sign-in security, budget alerts; confirm the five models respond | Both approve the shared formats; one real model call is priced correctly |
| 2 (11 Jan) | Generate 1,800 invoices with correct answers; scorer with tests | `call_model` with token counting and cost; first Lambda function | One agent processes one invoice on AWS |
| 3 (18 Jan) | `solve()` with all genes; starting agent’s accuracy measured | Ledger with reserve and settle; hard spending limit; four memory sizes | The limit stops a test run at $0.05 |
| 4 (25 Jan) | Evolution and random search replayed on recorded results | Record the results table; time each memory size | **Decision: does evolution win?** |
| 5–6 (1 Feb) | Improve mutation, following the week 4 result; add the stronger baseline | Step Functions run; failed jobs retried without double charging | A full generation runs without anyone touching it |
| 7–8 (15 Feb) | First live runs; compare them with the replays | Live family tree; first check against the AWS bill | A live run finishes inside its $2 limit |
| 9 (1 Mar) | Final test on unseen invoices | Three live runs; bill check within 5% | The main graph is final |
| 10 (8 Mar) | Second job type, only if on schedule | Tear-down and rebuild from code | The system rebuilds from the repository |
| 11–12 (15 Mar) | Report: method, results, limits | Report: architecture, cost accuracy; recorded demo as backup | Report submitted, demo rehearsed twice |

### Start here

- [ ] Avanish: run `python -m agents.practice.race` and read the three search methods
- [ ] Avanish: read the simulated market paper
- [ ] KV: set up the AWS account and a $5 budget alert
- [ ] KV: send your GitHub username to Avanish for repository access, and read PROGRESS.md
- [ ] Both: a 45-minute call to agree the shared formats

## The experiment

**A handful of live runs cannot prove that evolution wins.** In the practice race at $2, evolution beat plain random search 198 to 66, with 36 ties. Even with a real advantage that size, the chance of winning five decisive races out of five is only about 24%. Beating the stronger baseline is closer, at 162 to 88, so plan for at least 300 races. These practice numbers come from invented models, so they test the method and are not results.

The fix is to record once and replay many times:

1. Leave memory out and run each of the 360 remaining setups on the same 40 invoices. That is 14,400 jobs. Run the 360 choosing invoices only for setups that a race wants to pick. Over 900 races that is nearly all of them, so the whole table costs about $23, more than the $15 below. Stop after the first 40 invoices, about $5, and decide with real numbers (see docs/EXPERIMENT.md). Save every answer, token count and time.
2. Time the four memory sizes separately and use those timings to price compute.
3. Replay hundreds of evolution and random races from the saved table, at no model cost.
4. Use live runs to show that the replays match reality, and for the demo.

### Rules that keep it fair

- Evolution and random search get the same spending in each race. Compare them at several budgets, not one.
- Add a stronger baseline: random search that drops weak setups early. Beating only plain random search is a weak claim.
- Split the 1,800 invoices: 40 for searching, 360 for choosing the winner, 400 for judging the races, 1,000 touched once at the end. With only 60 for choosing, 68% of evolution’s picks failed on unseen invoices in the $2 practice race. With 360 it was still 37%. Now a pick must also be shown to pass with about 95% confidence, and half of the budget is kept for that. Failures fell to 6% on the same races, and are at 10% now that the practice race uses real prompt lengths.
- An agent passes if its accuracy is within 2 percentage points of the starting agent. The winner is the cheapest agent that passes.
- Set the reward so that the starting agent roughly breaks even. Fix it before the real races.
- The success rule is fixed in docs/EXPERIMENT.md: evolution wins significantly more races than early stopping (p < 0.05) at two or more budgets.

### If evolution does not win

First let a model rewrite prompts, which gives evolution choices that random picking from a list does not have. If it still ties, the project becomes an honest study of when evolution is worth its cost. That is still a valid final-year result.

## Cost and safety

The plan fits in $30. These are my estimates for a job with 1,200 input tokens, 150 output tokens, and 2 seconds on 512 MB of Arm Lambda, at list prices.

| Model | Input, $ per million tokens | Output, $ per million tokens | Cost of 5,760 jobs | Compute share |
| --- | --- | --- | --- | --- |
| Nova Micro | 0.035 | 0.14 | $0.44 | 18% |
| Nova Lite | 0.06 | 0.24 | $0.70 | 11% |
| gpt-oss-20b | 0.07 | 0.30 | $0.82 | 9% |
| Gemma 3 12B | 0.09 | 0.29 | $0.95 | 8% |
| Nova 2 Lite | 0.33 | 2.75 | $4.73 | 2% |

A run of 16 agents, 12 generations and 30 invoices is 5,760 jobs. An even mix of models costs about $1.50, so the earlier “under $1” estimate holds only if cheap models dominate. Compute matters for cheap models and barely matters for expensive ones, which is a finding worth plotting.

| Spending | Limit |
| --- | --- |
| Recorded results table, including choosing invoices | $15 |
| Three live runs at $2 each | $6 |
| Final test on unseen invoices, then prompt rewriting or a second job type | $7 |
| Reserve | $2 |

### Protection against a surprise bill

- The ledger enforces the limit itself. AWS cost data can take [about 24 hours](https://docs.aws.amazon.com/cost-management/latest/userguide/cost-data-delivery.md) to appear, so budget alerts are only a backup.
- Every model call has an output token limit, and every run has a limit and a stop button.
- KV tags the runner’s access role so that [Bedrock costs show up per role](https://aws.amazon.com/about-aws/whats-new/2026/04/bedrock-iam-cost-allocation) for the bill check.
- The repository is public, so no AWS keys, account numbers or real invoices go into it. Turn on GitHub secret scanning.
- A new AWS customer can get [up to $200 in credits](https://aws.amazon.com/free/faqs/). The free plan closes after 6 months or when credits run out, and it excludes some services, so check Bedrock access first.

## Main risks

| Risk | Early sign | Response |
| --- | --- | --- |
| Evolution only ties with random search | Week 4 replays | Add prompt rewriting, then report the result as it is |
| Invoices are too easy, so every model scores near 100% | Week 3 accuracy | Add messy layouts, missing fields and several currencies |
| Metered cost differs from the bill | First bill check in week 7 | Compare token counts by model, then compute time |
| A model is unavailable on KV’s account | Week 1 test calls | Swap in Ministral 3B or 8B |
| One of you falls behind | A “done when” slips by a week | Drop the second job type first, then dashboard polish |

## Still open

- Any report format your college requires.
- Whether KV’s AWS account is new enough for credits.
- Licences for public invoice sets. Start with generated invoices, and check the licence of a set such as FATURA before using it.

## Sources

Prices come from the AWS price lists for us-east-1: [Bedrock](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonBedrock/current/us-east-1/index.json), published 22 December 2026, and [Lambda](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AWSLambda/current/us-east-1/index.json), published 10 December 2026. The practice numbers come from 300 simulated races per budget, run with the code in agents/practice, seeds 2000 to 2299. The 68% comes from an earlier version, on seeds 1000 to 1299. Papers and AWS pages are linked where they are used.
