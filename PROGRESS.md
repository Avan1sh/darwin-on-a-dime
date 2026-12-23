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
- Nothing yet

**Doing next**
- Set up the AWS account and budget alert
- Confirm that the five models respond

**Blocked by**
- Repository access

**Needs from Avanish**
- Nothing yet

## Decisions

Newest first. Add a line when you both agree something that affects the other person.

- 2026-12-23: Avanish owns the agents, KV owns the cloud. The two halves meet only in `contracts/`.
