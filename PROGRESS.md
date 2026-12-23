# Progress

Read this before you start work. Update your own section, and only your own, each time you push.

Keep each list to its last five lines. Older history is in the commits.

## Avanish: agents

**Last done**
- 2026-12-23: 1,400 invoices with answers, the scorer and a no-AI baseline (`agents/invoices`)
- 2026-12-23: practice race with simulated models (`agents/practice`)

**Doing next**
- Agree the shared formats with KV
- Write `solve()`, the agent that asks a model to read an invoice
- Before any paid run: make the final choice stricter, because 34% of evolution's picks failed in the practice race

**Blocked by**
- Nothing

**Needs from KV**
- GitHub username, for repository access
- Comments on the drafts in `contracts/`
- OK with an invoice being `{"invoice_id", "text"}`? Use `agents.invoices.baseline.solve` as a stand-in agent until the real one exists

## KV: cloud

**Last done**
- 2026-12-23: runner that joins `solve()`, `call_model`, the scorer and the ledger (`cloud/runner.py`), tested on a simulated AWS only
- 2026-12-23: ledger and `call_model`, tested on a simulated AWS only (`cloud/ledger.py`, `cloud/metered.py`)
- 2026-12-23: AWS account created with a $5 monthly budget; wrote `cloud/check_models.py` to test the five models (not run on the account yet)
- 2026-12-23: proposed how `call_model` works, in `contracts/README.md`

**Doing next**
- Run `cloud/check_models.py` to confirm that the five models respond
- Confirm sign-in security on the AWS account
- Put the runner on Lambda at the four memory sizes, once the account is verified

**Blocked by**
- AWS has not verified the new account yet, so CloudShell and the model check have to wait

**Needs from Avanish**
- Review of the ledger pull request. It adds temperature 0 to `contracts/README.md`, as you asked, and `call_model` already sends it
- A pull request for `solve-agent`. The Lambda function imports `agents.reader.solve`

## Decisions

Newest first. Add a line when you both agree something that affects the other person.

- 2026-12-23: Avanish owns the agents, KV owns the cloud. The two halves meet only in `contracts/`.
