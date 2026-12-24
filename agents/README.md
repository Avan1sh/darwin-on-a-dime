# Agents

The invoice-reading agent, scoring, evolution and random search. Owner: Avanish.

## The agent

`reader/solve.py` holds `solve(genome, invoice, call_model)`, the function KV's runner calls. The genome decides how it works:

| Gene | Effect |
| --- | --- |
| `prompt_id` | `p1` spells out every rule. Each version after it drops something, down to `p6`, which only names the fields |
| `examples` | 0, 1 or 3 worked examples, taken from outside every split so no test question leaks |
| `input_mode` | `trimmed` squeezes gaps and cuts the middle of long invoices. On these text invoices it saves only about 6% of the invoice's tokens |
| `checking_step` | A second call that compares the first answer with the invoice |

The prompt is ordered instructions, examples, invoice. The model reads and plain code calculates. The model copies dates as printed and names the vendor's country. Code then turns `04/06/2026` into the right day for that country, `$` into `USD` or `CAD` and `16.230,68` into `16230.68`, and adds "net 30 days" to the issue date.

This split matters. On an earlier, easier set of invoices, Gemma 3 4B with prompt `p2` read 32 of 40 fully right when it had to convert dates and currencies itself, and 40 of 40 when it only copied them.

The present invoices are harder, and leave room to choose. On numbers from 1500 up, which belong to no split:

| Model | Prompt | Fully right |
| --- | --- | --- |
| Gemma 3 4B | `p2`, long | 30 of 32 |
| Gemma 3 4B | `p4`, short | 14 of 20 |
| Gemma 3 1B | `p2`, long | 1 of 16 |

These are small local tests, not project results: the models on AWS are different.

To try it with a free model on your own computer, install [Ollama](https://ollama.com), then:

```
ollama pull gemma3:4b
python -m agents.reader.try_local --model gemma3:4b --prompt p2 --invoices 10
```

It prints every mistake, which is the fastest way to improve a prompt.

## Invoices and scorer

```
python -m agents.invoices.generate --show 3   # look at three invoices and their answers
python -m agents.invoices.generate            # write all 1,800 to data/
python -m agents.invoices.baseline            # how far simple patterns get without AI
```

An agent receives `{"invoice_id", "text"}` and returns six fields as JSON. The answers are kept in a separate file.

| Field | Rule |
| --- | --- |
| `vendor` | The company sending the invoice, not the customer |
| `invoice_number` | As printed. `null` if there is none; an order number does not count |
| `issue_date` | `YYYY-MM-DD`. Digits are month first in the United States and day first in the United Kingdom, Germany and India |
| `due_date` | `YYYY-MM-DD`. "Net 30 days" means 30 days after the issue date. `null` if nothing is said |
| `currency` | Three-letter code. `$` means USD or CAD, depending on the vendor's country |
| `total` | This invoice's total with tax, before any deposit, such as `"1234.50"` |

A job is correct only if all six are right. The scorer forgives wrapping, such as code fences and capital letters. It never forgives a wrong value.

Every page is built to have traps, because a set that everyone passes gives evolution nothing to select:

- Half of the German invoices are in German and about a third of the Canadian ones in French.
- 40% do not name the country, only a city. Some Canadian companies bill in US dollars and say so.
- Other numbers and dates stand near the right ones: customer, order, delivery, earlier balance, discount for paying early.
- One in five has 8 to 20 lines.

| Invoices | Used for |
| --- | --- |
| 0 to 39 | Searching |
| 40 to 399 | Choosing the winner of one race |
| 2000 to 2399 | Judging the races. No search or choice uses them |
| 400 to 1399 | The final test, once. Do not look at results on these before then |
| 1400 to 1999 | Nothing. Worked examples and trying things out |

**Limits.** Every invoice comes from four layouts written by us, so real invoices will differ. They are plain text for now; PDF versions come later.

## Evolution

Agents earn a reward for a right answer, pay for every job, and lose three rewards for a wrong one. Those that run out of money go bankrupt. The five most profitable have children that differ by one gene, or sometimes two.

| File | What it does |
| --- | --- |
| `evolution/genome.py` | What an agent is made of, and how a child changes. The genome id spells out the genes |
| `evolution/search.py` | Evolution and its two rivals: random search, and random search that drops weak setups early |
| `evolution/choose.py` | The final decision, the same for all three |
| `evolution/bench.py` | Runs jobs and keeps the money without AWS. A version for AWS offers the same few calls |
| `evolution/record.py` | Runs the real `solve()` once per setup and invoice, then replays the saved results for free |
| `evolution/prices.py` | The cost of one job, from the price list in `cloud/prices.py` |

**The final decision** uses half of the budget. A candidate starts again on the 360 choosing invoices, which played no part in the search. It passes only if we can be about 95% sure that it is within 2 points of the starting agent. The cheapest one that passes wins. If none passes, the starting agent stays.

**Before a paid run:** the ledger on `main` pays rewards but has no penalty for a wrong answer yet. Without one, 75% of the practice agents that got under 60% right never went bankrupt. KV has the change ready on a branch.

## The experiment

`docs/EXPERIMENT.md` fixes the rules and what counts as success. The commands, in order:

```
python -m agents.experiment.plan                        # list the first jobs, in data/jobs.jsonl
                                                        # run them on AWS and save the rows as data/table.jsonl
python -m agents.experiment.races data/table.jsonl      # 900 races on the saved rows, about two minutes
python -m agents.experiment.report data/races.jsonl     # graphs and tables as one web page
python -m agents.experiment.tree data/table.jsonl       # the family tree of one race
python -m agents.experiment.final data/final.jsonl --winner <genome id>    # once, at the very end
```

If races need jobs that nobody recorded, the second command lists them in `data/missing.jsonl` with the price, and stops. Run those jobs, add the rows to the table and start it again.

`record_local.py` fills a table with a free model on your own computer, to rehearse the steps. Its rows name the local model, and every page made from them says that it is a rehearsal.

## Practice race

A free rehearsal of the main experiment, with the real evolution code. It needs Python 3.10 or newer and nothing else: no AWS, no installs.

```
python -m agents.practice.race                          # 200 races at three budgets, one to two minutes
python -m agents.practice.race --races 50               # quicker
python -m agents.practice.race --races 50 --tree tree.html   # also draw a family tree
python -m unittest discover -s agents/tests -t .        # tests
```

**The models are invented.** Prices are real and prompt lengths are measured, but accuracy and speed are made up in `practice/world.py`. The race tests the program and the experiment design. It says nothing about real models.

### What the practice race shows

300 races per budget, seeds 2000 to 2299 (`--races 300 --first-seed 2000`), wins–losses–ties for evolution:

| Budget per race | Against random search | Against early stopping |
| --- | --- | --- |
| $0.50 | 131–87–82 | 118–109–73 |
| $1.00 | 175–89–36 | 144–113–43 (p = 0.06) |
| $2.00 | 198–66–36 | 162–88–50 |

Evolution clearly beats random search at every budget. It clearly beats early stopping only at $2, and our success rule asks for two budgets. So if the real models behave like this world, the honest answer would be "not shown". The world matters too: with 12 worlds and 60 races in each, evolution won more $2 races than early stopping in 10 worlds and fewer in 2.

Winning more races is also not the whole story. At $2 the average final cost is 26% of the starting agent's, against 25% for both rivals, because evolution loses more when it goes wrong.

The strict final decision matters more than the search method. In an earlier version of this race, on these same seeds, the older rule let evolution pick an agent that failed on unseen invoices 37% of the time at $2. The strict rule brought that to 6%, and it is 10% now that prompt lengths are measured and a race can afford more candidates. The price is that some races end with no winner: 9% at $2 and 38% at $0.50.
