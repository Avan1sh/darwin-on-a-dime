# Shared formats (draft)

These three formats are the only link between the agent code and the cloud code. They are drafts until both people approve them in week 1.

| File | Written by | Describes |
| --- | --- | --- |
| `genome.schema.json` | Avanish | One agent's settings and its parents |
| `job_result.schema.json` | KV's runner, using Avanish's scorer | One agent's attempt at one invoice |
| `ledger_entry.schema.json` | KV | What that attempt cost and earned |

Money is stored as whole picodollars: 1 US dollar = 1,000,000,000,000 picodollars.

## The function between the two halves

```python
def solve(genome: dict, invoice: dict, call_model) -> dict:
    """Return the extracted fields. Written by Avanish."""

def call_model(prompt: str) -> str:
    """Send one prompt to the agent's model and return its reply. Supplied by KV."""
```

### `solve`

- `invoice` is `{"invoice_id": str, "text": str}`. It never contains the answer.
- The result must survive `json.dumps`, so give `total` as a string, not a `Decimal`. The runner passes `json.dumps(result)` to the scorer.
- Return `{}` if the model gave no usable answer. The scorer marks that `no_answer`.

### `call_model`

- KV's runner makes a new `call_model` for each job. It already knows the run, agent and invoice, and takes `model` and `max_output_tokens` from the genome. `solve` cannot choose a different model or limit.
- `prompt` is the whole input: instructions, examples and invoice text. Each call is separate, so a checking step puts the first answer in its second prompt.
- Every call uses temperature 0, so that the same job gives the same answer as far as the model allows and recorded results can be replayed.
- The reply is the model's final text, without any reasoning. Reasoning tokens still count as output tokens and are charged. A reply that reaches the output limit comes back cut short, not as an error.
- Before each call the ledger sets aside the worst-case cost, then corrects it to the real cost. The runner records tokens, time and cost, so `solve` does not.

### When a call fails

`call_model` raises an exception. `solve` must not catch it. The runner stops the job, marks it incorrect and writes one of these in the job result's `error`:

| `error` | Meaning |
| --- | --- |
| `null` | The job finished. The answer may still be wrong |
| `no_answer` | The scorer found no fields in the result |
| `cannot_afford` | The balance does not cover the worst-case cost. The call is not made and the agent is bankrupt |
| `model_error` | Bedrock still failed after KV's retries |
| `timeout` | The job passed the time limit, 6 seconds for now |
| `agent_error` | `solve` raised an error of its own |

Money already spent in a failed job stays spent. If the balance is only short because the agent's other running jobs have money set aside, the runner tries again later and the agent is not bankrupt.

### Rewards and penalties

Every job changes the agent's balance by `reward - penalty - model cost - compute cost`. A right answer earns the reward. A wrong one costs the penalty, so that a cheap agent that is mostly wrong goes bankrupt.

| Outcome | Reward | Penalty |
| --- | --- | --- |
| Right | yes | no |
| Wrong, `no_answer`, `timeout` or `agent_error` | no | yes |
| `model_error`, because AWS failed and not the agent | no | no |
| `cannot_afford`, because the agent is already bankrupt | no | no |

- Whoever starts a run sets both amounts. We plan a penalty of three times the reward.
- `penalty_pusd` in the ledger entry is zero or more, and is taken off the balance. A balance can drop below zero. The agent then goes bankrupt when it next has to pay for something.
- Neither amount is real money, so neither changes how much the run may still spend on AWS.

### Testing without AWS

Avanish can pass any function that takes a string and returns a string, such as `lambda prompt: '{"currency": "USD"}'`. KV can use any `solve` with the shape above.
