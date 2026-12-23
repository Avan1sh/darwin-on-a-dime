# Progress

Read this before you start work. Update your own section, and only your own, each time you push.

Keep each list to its last five lines. Older history is in the commits.

## Avanish: agents

**Last done**
- 2026-12-23: evolution engine (`agents/evolution`): earning, bankruptcy, children, both rivals, and replay of recorded jobs. The practice race now runs on it
- 2026-12-23: stricter final choice. In the $2 practice race, failed picks fell from 37% to 6% on the same races
- 2026-12-23: `solve()`, the agent itself, ready for KV's runner (`agents/reader`). It follows `contracts/README.md`
- 2026-12-23: 1,400 invoices with answers, the scorer and a no-AI baseline (`agents/invoices`)
- 2026-12-23: practice race with simulated models (`agents/practice`)

**Doing next**
- Improve the prompts on the 40 search invoices with a free local model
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
- 2026-12-23: AWS account created with a $5 monthly budget; wrote `cloud/check_models.py` to test the five models (not run on the account yet)
- 2026-12-23: proposed how `call_model` works, in `contracts/README.md`

**Doing next**
- Run `cloud/check_models.py` to confirm that the five models respond
- Confirm sign-in security on the AWS account

**Blocked by**
- AWS has not verified the new account yet, so CloudShell and the model check have to wait
- Repository access is sorted (GitHub username: Kevendrasp27)

**Needs from Avanish**
- Review of the `call_model` proposal in `contracts/README.md`

## Decisions

Newest first. Add a line when you both agree something that affects the other person.

- 2026-12-23: Avanish owns the agents, KV owns the cloud. The two halves meet only in `contracts/`.
