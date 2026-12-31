# Architecture

Terms such as Level, Rubric and Overall Score are defined in [GLOSSARY.md](../GLOSSARY.md). Reasons for the less obvious choices are in [adr/](adr/).

## Today

```
web/                          React + TypeScript, built into web/dist
   |  same origin, session cookie, /api/v1
   v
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

### Web app

FastAPI serves the built files itself (`app/web.py`), so the page and the API share one origin. That needs no CORS, and the session cookie never has to work across websites. Every address that is not part of the API returns the same page, whose router then shows the right screen. The page's security policy allows only our own scripts and styles.

| File in `web/src` | Purpose |
|---|---|
| `api.ts` | The only code that talks to the server: types, CSRF token, readable errors |
| `queries.ts` | Server data shared between screens (TanStack Query), so nothing copies it into its own state |
| `App.tsx`, `pages/` | The addresses and their screens |
| `components/` | What several screens share |
| `room/` | The room with five rings of light, described below |
| `drafts.ts` | Unsent answers, kept in the browser and removed at logout |
| `sample.ts` | The sample interview, which needs no server |

The types in `api.ts` are written by hand and follow `app/schemas.py`, so change both together. The rubric's weights are copied in `rubric.json`, and a test compares them with the server's.

#### The room

Each ring of light is one question, from the outside in, and its brightness is the score. The same rings are the logo and the small sign next to each interview in the list. They never carry information alone: every page also writes the scores.

The room is a real 3D scene, but the browser does not calculate one. Light adds up, so Blender renders the room once for each of the six lights (five rings and a lamp), in grey. A small WebGL program then adds those six pictures, each with its own colour and strength. That gives rendered quality for about 105 KB, at any combination of scores, and draws nothing while the room is still.

| File | Purpose |
|---|---|
| `web/art/room.py` | The scene and its three cameras, as a Blender 4.2 script |
| `web/art/pack.py` | Turns the renders into the small pictures in `web/src/room` |
| `web/src/room/lights.ts` | Mixes the lights in the browser |
| `web/src/room/Room.tsx` | The React component. Without WebGL it shows a finished picture instead |

To change the scene, run both scripts as described at their top, and keep the colours in `pack.py` and `lights.ts` the same.

#### Progress

`GET /interviews/progress` returns the latest 30 finished interviews that used the current rubric. Scores from another rubric are left out, because a line through both would compare things that are not comparable.

Links in emails carry their code after a `#`. Browsers never send that part to a server, so it stays out of logs. Opening a link changes nothing until the person presses the button, because mail programs open links by themselves.

`scripts/` holds commands for the owner: showing the interviews and this month's spending, cleaning up, and importing the old SQLite database. They use the same services as the routes. `scripts/demo.py` runs the whole app with a stand-in for OpenAI and a database of its own.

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

### The public website

[DEPLOYMENT.md](DEPLOYMENT.md) has the steps. One container serves the API and the web app, and `render.yaml` describes everything around it.

- **Settings.** The defaults suit a computer at home. If `APP_URL` is not a local address, `app/config.py` refuses to start until every setting that matters online is there, because a wrong one would fail silently: emails that never arrive, or a login limit shared by all visitors.
- **Health.** `/health` says that the app runs, and Render restarts it if not. `/health/ready` also tries the database, and is for monitoring. Render does not use it, because restarting the app does not repair a database.
- **Network addresses.** Behind a proxy, every connection seems to come from the proxy. The real address arrives in a header, but visitors can send headers too. The app reads only the one in `CLIENT_IP_HEADER`, and `scripts/check_site.py` tests on the live site that it cannot be faked.
- **Memory.** Hashing a password takes 19 MB on purpose, and each thread keeps that memory afterwards. Only four threads hash, and other requests wait for them. Without that, a burst of sign-ups filled the 512 MB of the server and killed it.
- **Error reports.** Everything logged as an error goes to Sentry, reduced in `app/error_reports.py` to a list of allowed fields. By default, Sentry's library would send request bodies and variables, which here means candidates' answers.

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
