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
```

KV supplies `call_model`. It calls Bedrock, counts tokens, charges the ledger and refuses a call that the agent cannot afford.
