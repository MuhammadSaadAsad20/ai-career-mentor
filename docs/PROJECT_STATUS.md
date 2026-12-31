# Project status

Last verified: 2026-12-31. Update this file at the end of each milestone. Only list something as working if it has been run.

## Checkpoint

Milestone 1 is merged. The code for **Milestone 2** (accounts and PostgreSQL) is finished and in review, following the spec and tickets in GitHub Issues (#3 to #15).

What is left needs the owner (#16): sign up, import the four real interviews, which are still only in SQLite, and set a spending limit in the OpenAI dashboard. After that, Milestone 3 is next.

## Working

| Feature | How it was verified |
|---|---|
| Create, list, view, answer, retry, end early and cancel, under `/api/v1` | Automated tests, and by hand on a running server with a stand-in for OpenAI |
| Rubric version 1, with the overall score calculated in code | Automated tests |
| Answers survive an LLM failure or a crash during evaluation | Automated tests |
| The whole workflow on PostgreSQL 18 | Automated tests, and by hand on a running server with a stand-in for OpenAI |
| Sign up, confirm an address and resend the code | Automated tests, and by hand on a running server with the local mailbox |
| Log in, stay logged in and log out, with CSRF protection | Automated tests, and by hand in Chrome on `localhost` and `127.0.0.1` |
| Reset a forgotten password by email, which logs out every device | Automated tests, and by hand with the local mailbox |
| Record what every OpenAI call cost, and stop new interviews at the monthly cap | Automated tests, and by hand on a running server with a stand-in for OpenAI |
| Three new interviews per account per day, and five evaluation attempts per answer, one at a time | Automated tests, and by hand on a running server with a stand-in for OpenAI |
| Delete an interview for good, even while an answer is being evaluated | Automated tests, and by hand on a running server with a stand-in for OpenAI |
| Delete an account with everything in it, even during an OpenAI call. Its spending stays, without a link to it | Automated tests, and by hand on a running server with a stand-in for OpenAI |
| `scripts/clean_up.py` removes accounts left unconfirmed for 7 days, and expired sessions, codes and attempts | Automated tests, and by hand on a running server with a stand-in for OpenAI |
| `scripts/import_sqlite.py` copies interviews from the old SQLite database into one account | Automated tests with sample data in the old schema, and a rehearsal with a copy of the real database |
| Interviews are private to the account that created them | Automated tests of every interview endpoint, and by hand with two accounts on a running server |
| Overlapping requests: double submission, cancelling or ending during an evaluation | Automated tests, and simultaneous requests to a running server |
| Timeouts, limited retries, and logs without candidate text | Automated tests against a fake network |
| Migration of the four existing interviews to the Milestone 1 schema | Automated tests, then every field compared with the backup after migrating the real database |

## Not verified

- Live OpenAI calls, for generation or evaluation. The prompts and the output format have not been tried on the real model.
- How well the prompt resists injection in practice. Tests prove only that candidate text is kept out of the instructions.

## Known problems

- Emails are limited per address, but one visitor can still sign up many different addresses. Add a limit per network address before launch.
- Behind a hosting provider's proxy, every visitor can seem to have the same network address, and failed logins would be counted together. Configure trusted proxies when deploying (Milestone 4).
- Somebody who deletes their account and signs up again gets three new interviews on the same day. The monthly cap still limits the cost.
- Nothing runs the clean-up command automatically. Schedule it when deploying (Milestone 4).
- Emails are sent only through a local mailbox. Sending real ones belongs to Milestone 4.

## Existing data

Never delete or change `career_mentor.db`. The app no longer uses it, but it holds the current copy of four interviews that must survive the import:

- Interviews 1 and 3 are early database tests with a legacy score but no questions. They are not corrupt.
- Interview 2 is a real, complete interview with a legacy score.
- Interview 4 is `in_progress`: it has questions, no answers and no score. It can be resumed.

An identical backup, made before the import, is `backups/career_mentor-2026-12-31-before-import.db`. The copy from before Milestone 1 is `backups/career_mentor-2026-12-22-before-milestone-1.db`. Neither is in Git. Code from before Milestone 1 needs that copy, because it cannot read the migrated database.
