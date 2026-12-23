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

The prompt is ordered instructions, examples, invoice. The model reads and plain code calculates: code turns `16.230,68` into `16230.68` and `€` into `EUR`, and adds "net 30 days" to the issue date.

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

## Practice race

A free rehearsal of the main experiment. It needs Python 3.10 or newer and nothing else: no AWS, no installs.

```
python -m agents.practice.race                          # 200 races at three budgets, a few minutes
python -m agents.practice.race --races 50               # quicker
python -m agents.practice.race --races 50 --tree tree.html   # also draw a family tree
python -m unittest discover -s agents/tests -t .        # tests
```

**The models are invented.** Token and Lambda prices are real, but accuracy, token counts and speed are made up in `practice/world.py`. The race tests the program and the experiment design. It says nothing about real models.

| File | What it does |
| --- | --- |
| `practice/genome.py` | What an agent is made of, and how a child changes |
| `practice/world.py` | Invented models and invoices, real prices |
| `practice/search.py` | Evolution, random search, and random search that drops weak setups early |
| `practice/race.py` | Runs the races and counts wins |
| `practice/tree.py` | Draws the family tree |

### What the practice race shows

300 races per budget, seeds 1000 to 1299 (`--races 300 --first-seed 1000`), wins–losses–ties for evolution:

| Budget per race | Against random search | Against early stopping |
| --- | --- | --- |
| $0.50 | 112–73–115 | 93–108–99 |
| $1.00 | 136–106–58 | 118–113–69 |
| $2.00 | 164–76–60 | 138–91–71 |

Winning more races is not the whole story. A pick that fails on unseen invoices saves nothing, and at $2 evolution's picks failed 34% of the time against 30% for random search. Averaged over all races, evolution's final cost was slightly higher: 42% of the starting agent's, against 38%.
