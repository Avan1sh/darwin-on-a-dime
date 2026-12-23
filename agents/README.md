# Agents

The invoice-reading agent, scoring, evolution and random search. Owner: Avanish.

## The agent

`reader/solve.py` holds `solve(genome, invoice, call_model)`, the function KV's runner calls. The genome decides how it works:

| Gene | Effect |
| --- | --- |
| `prompt_id` | `p1` spells out every rule. Each version after it drops something, down to `p6`, which only names the fields |
| `examples` | 0, 1 or 3 worked examples, taken from outside the 1,400 invoices so no test question leaks |
| `input_mode` | `trimmed` squeezes gaps and cuts the middle of long invoices, which costs fewer tokens |
| `checking_step` | A second call that compares the first answer with the invoice |

The prompt is ordered instructions, examples, invoice. The model reads and plain code calculates. The model copies dates as printed and names the vendor's country. Code then turns `04/06/2026` into the right day for that country, `$` into `USD` or `CAD` and `16.230,68` into `16230.68`, and adds "net 30 days" to the issue date.

This split matters. With Gemma 3 4B, a small free model, prompt `p2` read 32 of 40 fresh invoices fully right when it had to convert dates and currencies itself, and 40 of 40 when it only copied them. On 20 of the search invoices `p2` got all 20 and the short prompt `p4` got 13, so there is still a trade-off to search. These are local tests, not project results: the models on AWS are different.

To try it with a free model on your own computer, install [Ollama](https://ollama.com), then:

```
ollama pull gemma3:4b
python -m agents.reader.try_local --model gemma3:4b --prompt p2 --invoices 10
```

It prints every mistake, which is the fastest way to improve a prompt.

## Invoices and scorer

```
python -m agents.invoices.generate --show 3   # look at three invoices and their answers
python -m agents.invoices.generate            # write all 1,400 to data/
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

Invoices 0 to 39 are for searching, 40 to 399 for choosing the winner, and 400 to 1,399 stay unseen until the final test. Do not look at results on unseen invoices before then.

**Limits.** Every invoice comes from four layouts written by us, so real invoices will be harder. They are plain text for now; PDF versions come later.

## Evolution

Agents earn a reward for a right answer, pay for every job, and lose three rewards for a wrong one. Those that run out of money go bankrupt. The five most profitable have children that differ by one gene, or sometimes two.

| File | What it does |
| --- | --- |
| `evolution/genome.py` | What an agent is made of, and how a child changes. The genome id spells out the genes |
| `evolution/search.py` | Evolution and its two rivals: random search, and random search that drops weak setups early |
| `evolution/choose.py` | The final decision, the same for all three |
| `evolution/bench.py` | Runs jobs and keeps the money without AWS. A version for AWS offers the same few calls |
| `evolution/record.py` | Runs the real `solve()` once per setup and invoice, then replays the saved results for free |
| `evolution/prices.py` | AWS list prices |

**The final decision** uses half of the budget. A candidate starts again on the 360 choosing invoices, which played no part in the search. It passes only if we can be about 95% sure that it is within 2 points of the starting agent. The cheapest one that passes wins. If none passes, the starting agent stays.

**Before a paid run:** the ledger pays rewards but has no penalty for a wrong answer yet. Without one, 75% of the practice agents that got under 60% right never went bankrupt.

## Practice race

A free rehearsal of the main experiment, with the real evolution code. It needs Python 3.10 or newer and nothing else: no AWS, no installs.

```
python -m agents.practice.race                          # 200 races at three budgets, about a minute
python -m agents.practice.race --races 50               # quicker
python -m agents.practice.race --races 50 --tree tree.html   # also draw a family tree
python -m unittest discover -s agents/tests -t .        # tests
```

**The models are invented.** Token and Lambda prices are real, but accuracy, token counts and speed are made up in `practice/world.py`. The race tests the program and the experiment design. It says nothing about real models.

### What the practice race shows

300 races per budget, seeds 2000 to 2299 (`--races 300 --first-seed 2000`), wins–losses–ties for evolution:

| Budget per race | Against random search | Against early stopping |
| --- | --- | --- |
| $0.50 | 115–67–118 | 91–96–113 |
| $1.00 | 162–86–52 | 133–119–48 |
| $2.00 | 175–91–34 | 147–111–42 |

Early stopping is the rival to worry about: evolution clearly beats it only at $2, and the plan asks for a clear win at two budgets.

The stricter final decision matters more than the search method. At $2 on these same races, the older rule let evolution pick an agent that failed on unseen invoices 37% of the time. Now it is 6%. The price is that 17% of the races end with no winner, and with $0.50 it is about half. The new rule was set on seeds 0 to 199 and then checked once on these.

Averaged over all races at $2, evolution's final cost is 29% of the starting agent's, against 28% for random search and 25% for early stopping. It wins more races, but loses more when it goes wrong.
