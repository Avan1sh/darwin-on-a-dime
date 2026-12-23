# Working on this repository

Two people work here, each with their own Claude. Avanish (GitHub Avan1sh) owns `agents/` and `data/`. KV owns `cloud/` and `dashboard/`. They share `contracts/` and `docs/`.

## At the start of every session

1. Run `git pull`.
2. Read `PROGRESS.md` and `contracts/README.md`. Read `docs/PLAN.md` if you have not seen it.
3. If you do not know which person you are working for, ask.
4. Tell them what the other person changed or needs from them.

## While working

- Stay in your person's folders. If the other half must change, write it under "Needs from" in `PROGRESS.md`.
- Change `contracts/` only in a pull request that both people approve.
- Work on a branch and open a pull request. Never force-push `main`.
- Never commit AWS keys, account numbers or real invoices. This repository is public.
- Practice numbers from `agents/practice` come from invented models. Never present them as results.

## Before every push

- Run `python -m unittest discover -s agents/tests -t .` if you changed `agents/`.
- Update your person's section of `PROGRESS.md` in the same push. Leave the other section alone.

## Commits and pull requests

Author them as the person you work for. Do not add a Claude co-author line, a session link or a "Generated with" line, and do not add Claude as a collaborator. The same goes for pull request text and branch names, because a merge writes the branch name into the history.

Delete this file when the build is complete.
