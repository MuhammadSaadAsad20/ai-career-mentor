# Architecture

Terms such as Level, Rubric and Overall Score are defined in [GLOSSARY.md](../GLOSSARY.md). Reasons for the less obvious choices are in [adr/](adr/).

## Today

```
app/main.py                   FastAPI app, error responses
   v
app/routes/                   HTTP only: parse, respond
   v
app/services/                 interview workflow, scoring, accounts, sessions, rate limits
   |                  |
   v                  v
app/models.py      app/llm.py ------> OpenAI Responses API
   v
PostgreSQL, changed only through migrations/
```

`app/config.py` reads all configuration. `app/clock.py` is the only source of the current time, so tests can control it. `app/emails.py` is the only code that sends email, over SMTP. Emails go out after the response, so a slow mail server delays nobody and the response time does not show whether one was sent. `app/schemas.py` defines what the API accepts and returns.

Every API request passes two checks before its route runs, so a new route cannot forget them:

1. **Origin:** a change requested by another website is refused.
2. **Session:** the cookie is looked up. If it belongs to a session, every change also needs that session's CSRF token.

A route that needs a login asks for the current session, and gets `401` returned for it otherwise. All interview routes need one.

Services never decide who is logged in. Routes pass them the owner, and every interview query includes it. Another account's interview is therefore simply not found, and the response is the same `404` as for one that does not exist.

`scripts/` holds commands for the owner: showing the interviews and this month's spending, cleaning up, and importing the old SQLite database. They use the same services as the routes.

### Spending

`app/services/usage.py` records every LLM call in the `llm_usage` table:

1. Before the call, it is reserved at a cautious estimate and committed.
2. After the call, the estimate is replaced by the real cost, calculated from the reported tokens. If none were reported, for example after a timeout, the estimate stays, because OpenAI may still charge.

If the app crashes in between, the estimate stays too, so spending is never missed. The monthly cap is checked only when an interview is created. The month's total can therefore pass the cap slightly while started interviews are finished.

The same table enforces two more limits, counted in UTC days:

- **Three new interviews per account.** The place is the reservation itself, so simultaneous requests cannot pass the limit. A failed call gives its place back. Deleting an interview does not.
- **Five evaluation attempts per answer**, one at a time. A second attempt during a running one is refused.

A reservation older than ten minutes was left by a crash and no longer blocks anything.

When a request needs several locks, it takes them in one order: account, interview, usage record. Two requests that lock in different orders can wait for each other forever.

## Target for version 1

```
React + TypeScript
        |  same origin, session cookie
        v
FastAPI routes (/api/v1)     HTTP only: parse, authorise, respond
        v
Services                     interview workflow, scoring, limits
   |            |
   v            v
Database     LLM client      the only code that knows about OpenAI
```

One Docker container serves the API and the built frontend, backed by managed PostgreSQL.

### Rules

- Routes contain no business logic, and services know nothing about HTTP.
- Tests replace the LLM client with a fake. Automated tests never make paid calls.
- Configuration, including the model name, comes from environment variables in one place.
- Schema changes go through Alembic migrations.
- Add infrastructure only for a present need. There is no Redis or job queue in version 1.

### Interview workflow

1. Creating an interview generates and saves its questions together. If generation fails, nothing is saved.
2. An answer is saved **before** it is evaluated, so an LLM failure cannot lose it.
3. Evaluation runs in the same request with a strict timeout. If it fails, the answer is left pending and evaluation can be retried.
   - Ending early while an evaluation is pending skips the unanswered questions but keeps the interview `in_progress` until that evaluation succeeds, so a saved answer is never thrown away.
4. When every question is evaluated or skipped, the overall score is calculated and the interview completes.

| Status | Meaning |
|---|---|
| `in_progress` | Some question still needs an answer or evaluation. No score. |
| `completed` | Every question is evaluated or skipped, with at least one evaluated. Has a score. |
| `cancelled` | Discarded, or ended early with nothing evaluated. No score. |

### Rubric version 1

| Category | Weight |
|---|---|
| Technical correctness | 35% |
| Completeness | 20% |
| Relevance | 15% |
| Depth, including practical application | 15% |
| Clarity, including communication | 15% |

The LLM scores each category from 0 to 10, and code calculates the overall score. The interview's score is the average over evaluated questions. Evaluator certainty is reported but not scored.
