# Agents

The invoice-reading agent, scoring, evolution and random search. Owner: Avanish.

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
