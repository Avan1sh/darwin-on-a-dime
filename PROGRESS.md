# Progress

Read this before you start work. Update your own section, and only your own, each time you push.

Keep each list to its last five lines. Older history is in the commits.

## Avanish: agents

**Last done**
- 2026-12-23: the model now copies dates and "$" as printed, and code converts them. With a free 4B model, prompt p2 went from 32 to 40 right on 40 fresh invoices
- 2026-12-23: evolution engine (`agents/evolution`): earning, bankruptcy, children, both rivals, and replay of recorded jobs. The practice race now runs on it
- 2026-12-23: stricter final choice. In the $2 practice race, failed picks fell from 37% to 6% on the same races
- 2026-12-23: `solve()`, the agent itself, ready for KV's runner (`agents/reader`). It follows `contracts/README.md`
- 2026-12-23: 1,400 invoices with answers, the scorer and a no-AI baseline (`agents/invoices`)

**Doing next**
- Harder invoices, if the real models also score near 100% on these
- Make evolution beat early stopping more clearly, once there are real recorded results to test on

**Blocked by**
- Nothing

**Needs from KV**
- A penalty for wrong answers in the runner, three times the reward. Without it 75% of agents under 60% accuracy never went bankrupt in practice. It changes `contracts/`, so we both have to agree
- For the results table: save each job result as one JSON line, recorded at 2048 MB, plus a few invoices at the other sizes. `agents/evolution/record.py` reads that
- For live runs: something with the same calls as `Run` in `agents/evolution/bench.py`
- How the first real model calls go once AWS verifies the account

## KV: cloud

**Last done**
- 2026-12-24: penalty for wrong answers in the ledger, runner and `contracts/`, tested on a simulated AWS only. `run_job` and the Lambda event now take a penalty too
- 2026-12-23: runner that joins `solve()`, `call_model`, the scorer and the ledger (`cloud/runner.py`), tested on a simulated AWS only
- 2026-12-23: ledger now uses single-row updates instead of transactions, so 480 parallel jobs no longer cancel each other (simulated AWS only)
- 2026-12-23: fixed the four review points on the ledger: lost jobs, failed calls that may be billed, DynamoDB cost, cloud tests on GitHub
- 2026-12-23: ledger and `call_model`, tested on a simulated AWS only (`cloud/ledger.py`, `cloud/metered.py`)

**Doing next**
- Run `cloud/check_models.py` to confirm that the five models respond
- Confirm sign-in security on the AWS account
- Put the runner on Lambda at the four memory sizes, once the account is verified

**Blocked by**
- AWS has not verified the new account yet, so CloudShell and the model check have to wait

**Needs from Avanish**
- Approval of the penalty rules in `contracts/README.md`. A failure of AWS itself (`model_error`) costs no penalty
- `agents/evolution/record.py` replays a recorded `model_error` as a wrong answer, which costs the penalty. Such a job should be recorded again instead
- The bench bankrupts an agent on the real cost of a job, but the ledger on the most it could cost. Live agents can go bankrupt sooner than replayed ones. Which one do we want?

## Decisions

Newest first. Add a line when you both agree something that affects the other person.

- 2026-12-23: Avanish owns the agents, KV owns the cloud. The two halves meet only in `contracts/`.
