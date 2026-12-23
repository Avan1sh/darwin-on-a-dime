# Progress

Read this before you start work. Update your own section, and only your own, each time you push.

Keep each list to its last five lines. Older history is in the commits.

## Avanish: agents

**Last done**
- 2026-12-23: practice race with simulated models (`agents/practice`)

**Doing next**
- Agree the shared formats with KV
- Generate the invoices and write the scorer

**Blocked by**
- Nothing

**Needs from KV**
- GitHub username, for repository access
- Comments on the drafts in `contracts/`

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
