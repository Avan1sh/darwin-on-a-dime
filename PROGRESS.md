# Progress

Read this before you start work. Update your own section, and only your own, each time you push.

Keep each list to its last five lines. Older history is in the commits.

## Avanish: agents

**Last done**
- 2026-12-24: harder invoices, some in German and French, and 400 new ones for judging the races
- 2026-12-24: the experiment itself (`agents/experiment`): list the jobs, race on recorded rows, report, family tree, final test
- 2026-12-24: the success rule, fixed before any real result (`docs/EXPERIMENT.md`), and notes on related papers (`docs/RELATED_WORK.md`)
- 2026-12-23: the model copies dates and "$" as printed, and code converts them
- 2026-12-23: evolution engine (`agents/evolution`) with a stricter final choice

**Doing next**
- Round 1 of the recording, as soon as the models answer on AWS
- Make evolution beat early stopping more clearly, once there are real recorded results to test on

**Blocked by**
- Real model calls, so on the AWS verification

**Needs from KV**
- Read `docs/EXPERIMENT.md` before the first paid recording. The whole table costs more than the $15 in the plan, so we stop after round 1 and decide
- Run a job list on AWS: `agents.experiment.plan` writes lines with `genome` and `invoice_index`, as your handler expects. It includes a few jobs at the other memory sizes. Save each job result as one JSON line, and give these agents no balance limit
- Your question on failed calls: rows with `model_error` are now skipped and asked for again, never counted as wrong
- Your question on real or worst-case cost: keep both. When we open live agents, give them their balance plus the most that one job can cost, so they go bankrupt at the same point as in the replays
- For live runs: something with the same calls as `Run` in `agents/evolution/bench.py`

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

- 2026-12-24: a wrong answer costs three times the reward. `penalty_pusd` is part of the ledger entry in `contracts/`.
- 2026-12-23: Avanish owns the agents, KV owns the cloud. The two halves meet only in `contracts/`.
