# Project status

Last verified: 2026-12-22. Update this file at the end of each milestone. Only list something as working if it has been run.

## Checkpoint

Milestone 1 is built: the complete interview workflow runs through the API. **Next: Milestone 2** in [ROADMAP.md](ROADMAP.md).

## Working

| Feature | How it was verified |
|---|---|
| Create, list, view, answer, retry, end early and cancel, under `/api/v1` | Automated tests, and by hand on a running server with a stand-in for OpenAI |
| Rubric version 1, with the overall score calculated in code | Automated tests |
| Answers survive an LLM failure or a crash during evaluation | Automated tests |
| Overlapping requests: double submission, cancelling or ending during an evaluation | Automated tests, and simultaneous requests to a running server |
| Timeouts, limited retries, and logs without candidate text | Automated tests against a fake network |
| Migration of the four existing interviews | Automated tests, then every field compared with the backup after migrating the real database |

## Not verified

- Live OpenAI calls, for generation or evaluation. The prompts and the output format have not been tried on the real model.
- How well the prompt resists injection in practice. Tests prove only that candidate text is kept out of the instructions.

## Known problems

- No authentication: anyone who can reach the API can read every interview and spend OpenAI credit (Milestone 2). Do not deploy before then.
- Retrying the same pending evaluation several times at once makes several paid calls, though only one result is saved. The usage limits in Milestone 2 should cover this.

## Existing data

Never delete or recreate `career_mentor.db`; back it up before any schema change. Its four interviews must survive every migration:

- Interviews 1 and 3 are early database tests with a legacy score but no questions. They are not corrupt.
- Interview 2 is a real, complete interview with a legacy score.
- Interview 4 is `in_progress`: it has questions, no answers and no score. It can be resumed.

The copy from before Milestone 1 is `backups/career_mentor-2026-12-22-before-milestone-1.db`. It is not in Git. Code from before Milestone 1 needs that copy, because it cannot read the migrated database.
