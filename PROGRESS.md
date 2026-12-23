# Progress

Read this before you start work. Update your own section, and only your own, each time you push.

Keep each list to its last five lines. Older history is in the commits.

## Avanish: agents

**Last done**
- 2026-12-23: `solve()`, the agent itself, ready for KV's runner (`agents/reader`). It follows `contracts/README.md`
- 2026-12-23: 1,400 invoices with answers, the scorer and a no-AI baseline (`agents/invoices`)
- 2026-12-23: practice race with simulated models (`agents/practice`)

**Doing next**
- Improve the prompts on the 40 search invoices with a free local model
- Real evolution code that uses `solve()`, replacing the practice world
- Before any paid run: make the final choice stricter, because 34% of evolution's picks failed in the practice race

**Blocked by**
- Nothing

**Needs from KV**
- `call_model` should send temperature 0, so the same job gives the same answer and results can be replayed. Please add it to `contracts/README.md`
- How the first real model calls go once AWS verifies the account

## KV: cloud

**Last done**
- 2026-12-23: runner that joins `solve()`, `call_model`, the scorer and the ledger (`cloud/runner.py`), tested on a simulated AWS only
- 2026-12-23: fixed the four review points on the ledger: lost jobs, failed calls that may be billed, DynamoDB cost, cloud tests on GitHub
- 2026-12-23: ledger and `call_model`, tested on a simulated AWS only (`cloud/ledger.py`, `cloud/metered.py`)
- 2026-12-23: AWS account created with a $5 monthly budget; wrote `cloud/check_models.py` to test the five models (not run on the account yet)
- 2026-12-23: proposed how `call_model` works, in `contracts/README.md`

**Doing next**
- Run `cloud/check_models.py` to confirm that the five models respond
- Confirm sign-in security on the AWS account
- Put the runner on Lambda at the four memory sizes, once the account is verified

**Blocked by**
- The ledger has to handle a full generation of parallel jobs before it is merged
- AWS has not verified the new account yet, so CloudShell and the model check have to wait

**Needs from Avanish**
- Please do not merge the ledger pull request yet. Your four points are fixed and `contracts/README.md` now says temperature 0, but a load model shows that many parallel jobs still get stuck on the run's single spending row

## Decisions

Newest first. Add a line when you both agree something that affects the other person.

- 2026-12-23: Avanish owns the agents, KV owns the cloud. The two halves meet only in `contracts/`.
