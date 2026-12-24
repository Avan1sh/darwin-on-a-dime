# The experiment, fixed in advance

Written on 24 December 2026, before any AWS model had answered a single invoice. If something here has to change later, add a dated line under "Changes" and say why, so nobody can say that the rule was fitted to the result.

**Status:** proposed by Avanish. KV should read it before the first paid recording.

## Question

With the same money, does evolution find a cheaper agent that is still accurate than two simpler searches do?

| Method | What it does |
| --- | --- |
| Evolution | Agents earn, pay and go bankrupt. The most profitable have children with one or two changed genes |
| Early stopping | Random setups, and the weaker half is dropped after 10 and after 20 invoices |
| Random search | Random setups, each tried on all 40 search invoices |

Early stopping is the rival that counts. Beating plain random search is a weak claim.

## Rules

1. **Races.** 300 at each of three budgets: $0.50, $1.00 and $2.00. Every method gets the same budget, and half of it is kept for the final choice.
2. **Replay.** Each setup reads each invoice once on AWS. Races replay those saved results, so 900 races cost nothing extra.
3. **Final choice.** The same for every method: the cheapest candidate for which we can be about 95% sure, on the 360 choosing invoices, that it is within 2 points of the starting agent. If there is none, the starting agent stays.
4. **Judging.** Each pick is measured on 400 other invoices, 2000 to 2399, which no search or choice uses. A pick more than 2 points below the starting agent there has failed and saves nothing.
5. **Win.** The lower final cost per invoice wins the race. Costs within 1% of each other are a tie.
6. **Success.** Evolution wins significantly more races than early stopping does (two-sided sign test without ties, p < 0.05) at two or more of the three budgets. Anything else is reported as "not shown".
7. **Final test.** One winner, chosen before anybody looks, reads the 1,000 unseen invoices once. It passes if we can be about 95% sure that it is within 2 points of the starting agent.

We also report the average final cost with a 95% range, failed picks, and races that found nothing, because a method can win more races and still be worse on average.

## What this can and cannot show

All races replay one table: one job, one set of invoices, five models. The p-value covers the luck of the search, not the luck of having picked this job. So the honest claim is "on this job", and a second job type is the best use of any time left.

One lucky setup can decide everything. Hundreds of races share the same choosing invoices, so a cheap setup that passes there by luck is picked again and again, more often by the method that searches best. In one invented world this gave evolution a failed pick in 65% of the $2 races, against 13% for random search. In another it was 0% for both. The report therefore shows how many races ended with the same agent. If that is more than half, say so next to the result.

## Order of work and cost

| Round | Command | Jobs | Cost on AWS, estimated |
| --- | --- | --- | --- |
| 1. All 360 setups on 40 invoices, starting agent on 760 more, 60 jobs to time the other memory sizes | `python -m agents.experiment.plan` | 15,220 | about $5.50 |
| 2. Candidates on the choosing invoices, then picks on the judging invoices | `python -m agents.experiment.races data/table.jsonl`, repeated | tens of thousands | about $18 |
| 3. Both agents on the unseen invoices | `python -m agents.experiment.final` | 2,000 | under $2 |

The estimate uses our real prompt lengths and list prices, but how many candidates get checked comes from the invented practice world.

**Round 2 costs more than the $15 in the plan.** Over 900 races nearly every setup gets checked by some race. So stop after round 1 and decide with real numbers. The race command prints the price of each round before anybody pays. If it is too much, leave out the checking step (`plan --no-check`). That halves the number of setups and brings the whole table from about $23 to about $9, but one gene fewer can then evolve. Decide this once, before the first race, and write it under "Changes".

## Changes

None yet.
