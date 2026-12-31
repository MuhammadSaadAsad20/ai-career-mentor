# Roadmap

One branch and pull request per milestone. A milestone is done when its tests pass and [PROJECT_STATUS.md](PROJECT_STATUS.md) is updated.

## Version 1: text interviews, live online

Technical interviews only, five questions each. Feedback appears after each answer, and answers are final.

### Milestone 1: complete interview workflow (done)

- Back up the database.
- Move to the modular structure in [ARCHITECTURE.md](ARCHITECTURE.md), with central configuration.
- Add Alembic, starting from the existing schema. Stay on SQLite.
- Migrate existing interviews: keep all four, mark old scores as legacy, and make interview 4 `in_progress` with no score.
- Under `/api/v1`: create, list with pagination, and view interviews; submit an answer; retry a pending evaluation; end early; cancel.
- Let the candidate override the suggested difficulty.
- Score with rubric version 1, treating candidate text as untrusted.
- Add request timeouts, limited retries, consistent errors, and logging of latency and token usage.
- Test the whole workflow with a fake LLM.
- Retire the CLI once the API covers it.

### Milestone 2: accounts and PostgreSQL (merged, the owner's import is left)

- Move to PostgreSQL, with Docker Compose for local use.
- Email and password (Argon2id), email verification, password reset, and server-side sessions with CSRF protection.
- Ownership checks on every interview, proved by tests.
- Assign the existing interviews to the owner's account.
- Three new interviews per user per day, and a $10 monthly spending cap. At the cap, started interviews can still finish.
- Interview and account deletion. Remove unverified accounts after 7 days.

### Milestone 3: web app (done)

- React, TypeScript, Vite and Tailwind.
- Sign-up, login, interview setup, live interview, results, history and settings.
- A public read-only sample interview, labelled as a sample. For now it is written by hand and says so, because no interview with the real AI exists under rubric version 1. Replace it with a real one before launch.
- A clear notice at sign-up that answers are sent to OpenAI.

### Milestone 4: launch (code in review, the launch itself is left)

- Deploy to Render with managed PostgreSQL, a custom domain, and email through Resend.
- Error reporting, health and readiness checks, backups.
- A limit on emails per network address, and a nightly clean-up.
- The owner launches it with [DEPLOYMENT.md](DEPLOYMENT.md), because that needs accounts, a domain and payments.

### Version 1 is done when

- A new user can sign up, finish an interview and see their history on the live site, on desktop and mobile.
- Tests prove users cannot see each other's data.
- About 20 sample answers (strong, weak, off-topic, prompt injection) are scored sensibly by the real model. This test costs money and runs only on demand.
- A database backup has been restored successfully.
- Logs contain no answers, emails or passwords.

## Later releases, in order

1. Behavioural interviews, with their own rubric.
2. Resume upload and analysis, feeding question generation.
3. Spoken answers, transcription and delivery metrics.
4. Adaptive question selection.
5. Learning roadmaps and progress analytics.
6. Coding interviews, with candidate code run only in an isolated sandbox.

## Out of scope

- Webcam analysis: the highest privacy risk for the least coaching value.
- Emotion detection: see [ADR 0002](adr/0002-no-emotion-detection.md).
