# AI Career Mentor

A coaching product in which candidates practise job interviews and get AI-assisted feedback. Built as a serious portfolio project, so the owner must be able to explain every part of it.

## Start here

Read `docs/PROJECT_STATUS.md` for the current checkpoint and known problems, then `docs/ROADMAP.md` for the next milestone. Follow `docs/ARCHITECTURE.md` for structure and rules.

## Commands

```bash
pip install -r requirements.txt pytest httpx
docker compose up -d --wait
python -m pytest tests -q
python -m alembic upgrade head
python -m uvicorn app.main:app --reload
python scripts/demo.py   # The whole app at http://127.0.0.1:8001 without paid calls, on its own database

cd web
npm ci
npm run build            # Also checks the types. FastAPI serves the result
npm test
npm run dev              # While changing the web app: http://localhost:5173, with the API running
```

## Rules

- Never delete, change or commit `career_mentor.db`. It holds the current copy of the owner's interviews until they are imported into PostgreSQL.
- Never delete the development database or its Docker volume without asking. Back it up before any schema change once it holds real interviews.
- Never print, overwrite or commit `.env`.
- Automated tests must not make paid OpenAI calls. Ask before running anything that does.
- Treat candidate answers and uploaded files as untrusted, especially in prompts.
- Work on one milestone at a time, on its own branch, ending in a pull request the owner merges.
- Only document a feature as working once it has been run.
- Update `docs/PROJECT_STATUS.md` when a milestone ends.
- Explain architectural decisions in practical terms. The owner knows Python, so skip basic syntax.

## Agent skills

### Issue tracker

Issues and specs are tracked in this repo's GitHub Issues, via the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

The five default labels: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.
