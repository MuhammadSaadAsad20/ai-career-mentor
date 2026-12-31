# AI Career Mentor

[![CI](https://github.com/MuhammadSaadAsad20/ai-career-mentor/actions/workflows/ci.yml/badge.svg)](https://github.com/MuhammadSaadAsad20/ai-career-mentor/actions/workflows/ci.yml)

**Status: under construction.** The complete text interview workflow works in the browser. It is not
ready to deploy, so run it only on your own machine. Speech and resume features are planned and not
built.

A web app for practising technical interviews. It generates questions for a role with an LLM, scores
each typed answer against a fixed rubric, and shows what worked, what to improve and a stronger answer.

![The front page: two chairs in a dark room, facing five nested rings of coloured light](docs/images/front-page.webp)

The room is the interface. Each ring of light is one of the five questions. It is dark until you answer,
and a better score makes it brighter.

![A finished interview, with its score and the room lit by the five answers](docs/images/sample-result.webp)

## What works today

- Suggests a level and difficulty from years of experience. The candidate can pick another difficulty.
- Generates five technical questions for the role.
- Scores each answer from 0 to 10 for technical correctness, completeness, relevance, depth and
  clarity, with strengths, improvements and a model answer.
- Calculates the overall score in code, from fixed rubric weights.
- Saves every answer before scoring it, so a failed AI call never loses one and can be retried.
- Lets an interview be resumed, ended early, cancelled or deleted for good.
- Lets people sign up, confirm their email address, log in, log out, reset a forgotten password
  and delete their account.
- Keeps each interview private to the account that created it.
- Stops new interviews once OpenAI spending reaches a monthly cap, $10 by default. Started ones can
  still be finished.
- Allows three new interviews per account per day, and five evaluation attempts per answer per day,
  counted in UTC.
- Shows progress: overall and category scores over time, and the category to practise next. The list of
  interviews can be filtered and searched.
- Prints a finished interview, or saves it as a PDF, and can read questions aloud with a voice on your
  own device.
- Does all of this in a web app for desktop and mobile, light and dark, with a sample interview that
  needs no account. Unsent answers are kept in the browser, so a reload does not lose them.

## API

All paths start with `/api/v1`. Interactive documentation is at `/docs` when the server is running.

| Request | Purpose |
|---|---|
| `POST /auth/signup` | Create an account and email a confirmation code |
| `POST /auth/verify-email` | Confirm the address with that code |
| `POST /auth/resend-verification` | Email another code |
| `POST /auth/forgot-password` | Email a code for choosing a new password |
| `POST /auth/reset-password` | Choose a new password with that code, which logs out every device |
| `POST /auth/login` | Log in, which sets a session cookie |
| `POST /auth/logout` | Log out of this browser |
| `GET /site` | View the contact address for the privacy page. Needs no login |
| `GET /account` | View the logged-in account and its CSRF token |
| `DELETE /account` | Delete the account and its interviews for good, after checking the password |
| `POST /interviews` | Create an interview and its questions |
| `GET /interviews?limit=20&offset=0` | List interviews, newest first. Filter with `status`, and with `role` for part of its name |
| `GET /interviews/progress` | View scores over time, and how many interviews are left today |
| `GET /interviews/{id}` | View one interview with its answers and feedback |
| `POST /interviews/{id}/questions/{question_id}/answer` | Submit a final answer and get feedback |
| `POST /interviews/{id}/questions/{question_id}/evaluation` | Retry a failed evaluation |
| `POST /interviews/{id}/end` | End early and skip the remaining questions |
| `POST /interviews/{id}/cancel` | Discard the interview, but keep it in the list |
| `DELETE /interviews/{id}` | Delete the interview and everything in it for good |

The web app uses only this API. Interviews need a login. While logged in, send the CSRF token from `GET /account` as the
`X-CSRF-Token` header with every `POST` and `DELETE`.

Every error has the same shape: `{"error": {"code": "...", "message": "..."}}`. When a
daily or hourly limit is reached, it also has `retry_at`, the time to try again.

## Run it

Requires Python 3.11 or newer, Node.js 24.15 or newer, and Docker.

```bash
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
docker compose up -d --wait
cd web
npm ci
npm run build
cd ..
```

The app sends no real email. Read what it sent, including the link that confirms your address, in the
local mailbox at http://127.0.0.1:8025.

### Try it without paying

```bash
python scripts/demo.py
```

This opens the whole app at http://127.0.0.1:8001 with canned questions and feedback. It needs no API
key, and keeps its data in a database of its own. Log in with the address and password that it prints, to
see an account with a few made-up interviews.

### Use the real AI

```bash
copy .env.example .env
```

Add your OpenAI API key to `.env`. Then create or update the tables and start the server:

```bash
python -m alembic upgrade head
python -m uvicorn app.main:app --reload
```

Open http://localhost:8000. If you use another address, set `APP_URL` in `.env`, because the links in
emails start with it.

If your browser does not stay logged in on `http://localhost`, as in Safari, add
`SECURE_COOKIES=false` to `.env`. It has no effect on a real website.

To see this month's OpenAI spending, run `python scripts/show_spending.py`. The app calculates it from
the prices in `app/config.py`, so also set a limit in the OpenAI dashboard, in case of a bug here.

`python scripts/clean_up.py` removes accounts that were not confirmed within 7 days, and expired
sessions, codes and sign-in attempts. Run it whenever you like. On the website it runs every night.

`docker compose stop` stops both and keeps your interviews. `docker compose down --volumes` deletes the
data for good.

### Import interviews from an older version

Older versions kept interviews in a SQLite file, `career_mentor.db`. To copy them into PostgreSQL, sign
up and confirm your address, then run this once, before creating any interview:

```bash
python scripts/import_sqlite.py career_mentor.db you@example.com
```

It only reads the file, compares every record afterwards, and changes nothing if there is any problem.

### Put it online

[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) explains how to launch it on Render, what that costs, and how
to back it up. To run the same container here, without an OpenAI key:

```bash
docker build -t ai-career-mentor .
docker run --rm --network ai-career-mentor_default -p 127.0.0.1:8002:10000 -e APP_URL=http://localhost:8002 -e SMTP_HOST=mailbox -e DATABASE_URL=postgresql://career_mentor:career_mentor@postgres:5432/career_mentor ai-career-mentor
```

### Change the web app

With the server running, run `npm run dev` in `web` and open http://localhost:5173, which shows changes
at once. Run `npm run build` to update what the server shows.

## Tests

```bash
docker compose up -d --wait
pip install pytest httpx
python -m pytest tests -q
cd web
npm test
```

The tests run the whole workflow with a fake LLM, on temporary PostgreSQL databases that they create
and delete. They never touch your interviews, need no API key and make no paid calls. The web app's tests
use a fake server. CI runs all of them on every push, and builds and starts the container.

## Project docs

- [Project status](docs/PROJECT_STATUS.md): what is verified, and known problems
- [Architecture](docs/ARCHITECTURE.md): the design today and the target for version 1
- [Deployment](docs/DEPLOYMENT.md): launching, backups and error reports
- [Roadmap](docs/ROADMAP.md): milestones, and what comes after version 1
- [Glossary](GLOSSARY.md) and [decision records](docs/adr/)
