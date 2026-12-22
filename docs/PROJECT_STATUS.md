# Project status

Last verified: 2026-12-22. Update this file at the end of each milestone. Only list something as working if it has been run.

## Checkpoint

The plan is agreed and written down. **Next: Milestone 1** in [ROADMAP.md](ROADMAP.md). No application code has changed since the audit.

Before Milestone 1, the working copy must be moved out of OneDrive, which can sync `.env` and lock or corrupt a live SQLite file.

## Working

| Feature | How it was verified |
|---|---|
| Level and difficulty mapping | Automated tests |
| `GET /health`, request validation on `POST /interviews` | Automated tests |
| `POST /interviews`, `GET /interviews/{id}` | Run by hand with a mocked LLM and a temporary database |
| `GET /interviews` | Run by hand against a copy of the real database |
| SQLite database | Integrity check passed: 4 interviews, 10 questions, 5 answers |
| Configured model `gpt-5.6-luna` | Listed in OpenAI's documentation with structured output support |

## Not verified

- Live OpenAI calls, for generation or evaluation.
- The CLI (`main.py`) from start to finish.

## Known problems

To fix in Milestone 1:

- `POST /interviews` accepts a whitespace-only name.
- It saves an interview even when the LLM returns no questions.
- An empty LLM result is reported as "Unable to save the interview".
- Unanswered interviews are stored with a score of 0.0.
- The API cannot accept answers and does not return question IDs.
- SQLite foreign keys are not enforced, and a question can have more than one answer row.
- Candidate text is placed directly in the evaluation prompt, so it is open to prompt injection.
- The LLM returns an overall score that can disagree with its category scores.
- `database.py` creates tables and prints when imported, so running the tests touches the real database file.
- The model name is hardcoded twice, and no request timeout is set.
- `datetime.utcnow()` is deprecated.

To fix later:

- No authentication: anyone who can reach the API can read every interview and spend OpenAI credit (Milestone 2). Do not deploy before then.
- The CLI saves only at the end, so a crash loses all answers. It will be retired, not fixed.

## Existing data

Never delete or recreate `career_mentor.db`; back it up before any schema change. Its four interviews must survive every migration:

- Interviews 1 and 3 are early database tests with a score but no questions. They are not corrupt.
- Interview 2 is a real, complete interview.
- Interview 4 has questions but no answers. Its 0.0 is a placeholder, not a score.
