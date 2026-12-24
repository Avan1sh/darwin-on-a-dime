# Related work

Notes for the report, from a search on 24 December 2026. The summaries were made with an AI tool, so read a paper yourself before you cite it, and check every number.

## Closest to us

| Paper | What it does | What we do that it does not |
| --- | --- | --- |
| [LLM Evolution in a Simple Simulated Market](https://arxiv.org/abs/2610.24033) (Pilgrim et al.) | 20 agents earn, go bankrupt and are replaced by mutated copies. A neutral run without payments separates selection from luck. When only tokens cost money, accuracy fell from 37% to 10% | Real prices, more genes than the prompt, and rival searches with equal money |
| [Economy of Minds](https://arxiv.org/abs/2606.02859) (Qi et al.) | Agents bid for turns, pay rent, go bankrupt and are replaced by changed prompts. Beats several agent designs | The model is fixed, and money is internal instead of a cloud bill |
| [Which Model for Which Role?](https://arxiv.org/abs/2610.26676) (Xie et al.) | Finds good and cheap models per role with Bedrock prices, by replaying saved results. Compares with random configurations and six other methods | Only the model changes. No compute cost and no bill check |
| [Cost-Aware Multi-Objective Bandits](https://arxiv.org/abs/2608.04333) (Xue et al.) | Searches model, temperature, length and prompt style with a token budget | Tokens instead of dollars, and no evolution |
| [CAPO](https://arxiv.org/abs/2504.16005) (Zehle et al.) | Evolves prompts and drops weak ones early to save evaluations | Only the prompt and examples change |
| [AgentOpt](https://arxiv.org/abs/2612.17228), [ARTEMIS](https://arxiv.org/abs/2512.09108) | See `PLAN.md` | See `PLAN.md` |

## Why the rivals and the budget rule matter

- [Is Evolution Worth Its Tokens?](https://arxiv.org/abs/2611.40326) (Xu et al.) charges every call to one budget. Independent attempts then beat two well-known evolution systems at writing programs. So "evolution wins" is not a safe guess, and equal spending is the right comparison.
- [Where Should the Evaluation Budget Go?](https://arxiv.org/abs/2610.37276) (Luo et al.) spends little on each candidate during the search and keeps a large part for the final choice. Leaving out that final choice cost them accuracy. We do the same: 40 invoices to search, 360 to choose, half of the money each.
- [Compute Allocation in Evolutionary Search](https://arxiv.org/abs/2605.29268) (Xing et al.) finds that evolving helps where there is room to improve, and hardly at all when a task is nearly solved. That is one reason why our invoices must not be too easy.
- [Self-Evolving Recommender Systems](https://www.preprints.org/manuscript/202610.2336/v1) checks 27 systems. None ran random search with an equal budget over its own choices.

## What we can claim

Each part exists already: bankruptcy as selection, evolving prompts, choosing models by Bedrock price, replaying saved results. We did not find the combination in this search:

> Model, prompt, workflow and Lambda memory evolve together under one metered cost that is checked against the real AWS bill, and evolution is compared with early stopping at equal spending under a rule fixed in advance.

Say "we did not find", never "we are the first". Do not claim the bankruptcy idea as ours.

## Worth borrowing

- A neutral run where agents die at random, to show that selection causes the improvement and not drift (Pilgrim et al.). It is free on replayed results.
- Choosing the search invoices that separate agents best, instead of any 40 (Luo et al.). Only on search invoices, never on the others.
