# Putting it online

The app runs on [Render](https://render.com) from [render.yaml](../render.yaml): one container with the web app and the API, a PostgreSQL database, and a clean-up job each night. Emails go out through [Resend](https://resend.com). Errors can be reported to [Sentry](https://sentry.io).

**Cost, from Render's prices on 31 December 2026:** about $14.30 a month. That is $7 for the web service, $6 for the database, $0.30 for its 1 GB of storage, and at least $1 for the clean-up job. A domain costs extra. Resend's free plan sends 100 emails a day. OpenAI is charged separately, and the app stops new interviews at $10 a month.

Render's free plan does not fit: it blocks the port for sending email, and deletes the database after 30 days.

## Before the first launch

1. **Domain.** Buy one, or use one you have. Resend sends emails only from a domain that you control.
2. **Resend.** Add the domain and the DNS records that it shows. Then create an API key that may only send.
3. **OpenAI.** Create a separate key for the website, and set a monthly limit in the OpenAI dashboard. Leave data sharing off there: the privacy page says that answers are not used for training.
4. **Sentry,** if you want it. Create a Python project and copy its DSN.

## Launch

1. In Render, choose **New > Blueprint** and select this repository. Render asks for:

   | Setting | Example |
   |---|---|
   | `APP_URL` | `https://mentor.example.com` |
   | `EMAIL_FROM` | `AI Career Mentor <hello@example.com>`, on the domain in Resend |
   | `CONTACT_EMAIL` | An address you read. Everybody can see it on the privacy page |
   | `SMTP_PASSWORD` | The Resend API key |
   | `OPENAI_API_KEY` | The key for the website |
   | `SENTRY_DSN` | The DSN, or leave it empty |

   If something is missing or unsafe, the app refuses to start and the log says what to fix. The database tables are created before the first start.

2. In the web service, open **Settings > Custom Domains**, add the domain and set the DNS record that Render shows. Render takes care of the certificate.

3. Check the website from your computer:

   ```bash
   python scripts/check_site.py https://mentor.example.com
   ```

   Do not launch if "Visitors cannot fake their network address" fails. Render's documentation does not say which header to trust, so this check tries it. `CLIENT_IP_HEADER` is set to `cf-connecting-ip`, because Render's traffic comes through Cloudflare. Ask Render's support if that has changed.

4. Go through it yourself, on a computer and on a phone: sign up, open the emailed link, finish an interview, find it in the history. This makes paid calls to OpenAI.

5. When the domain works, turn off **Render Subdomain** in the same settings, so that the website has one address.

6. Let a free uptime monitor of your choice open `https://mentor.example.com/health/ready` every few minutes. It answers `503` when the database cannot be reached.

## Keeping the privacy page true

`/privacy` tells visitors what the app stores, for how long, and who receives it. A test compares the periods with the code. You keep the rest true: change the page before you change the host, the email service, the region, the backups or what the app sends to OpenAI. It describes the app and is not legal advice. Have it checked before you charge money or advertise.

## Changing the live website

Merge a pull request. Render waits for the tests, builds the image, runs new migrations, and moves visitors over once the new version answers. If any step fails, the old version stays online. Requests that are still running get 90 seconds to finish.

To go back, choose **Rollback** on an earlier deployment in Render. That does not undo a migration, so a migration must always leave the tables usable for the version before it.

## Backups

Render can restore a paid database to any moment of the last three days. For longer:

1. Once a month, and before every release with a migration, open the database's **Recovery** page and choose **Create export**. Download it, because Render deletes it after seven days. It contains private answers, so keep it as safe as a password. Delete it after three months, as the privacy page promises.
2. Now and then, prove that an export can be restored, in a new database on your computer:

   ```bash
   docker compose cp EXPORT.dir.tar.gz postgres:/tmp/export.tar.gz
   docker compose exec postgres createdb -U career_mentor restore_test
   docker compose exec postgres sh -c 'mkdir /tmp/export && tar -xzf /tmp/export.tar.gz -C /tmp/export'
   docker compose exec postgres sh -c 'pg_restore -U career_mentor -d restore_test --no-owner --no-privileges -Fd $(dirname $(find /tmp/export -name toc.dat))'
   ```

   Compare some numbers with the website, for example the interviews. Then remove the copy:

   ```bash
   docker compose exec postgres psql -U career_mentor -d restore_test -c 'SELECT count(*) FROM interviews'
   docker compose exec postgres dropdb -U career_mentor restore_test
   docker compose exec postgres sh -c 'rm -r /tmp/export /tmp/export.tar.gz'
   ```

After a disaster, restore to a **new** database on the Recovery page, check it, and then point `DATABASE_URL` of both services at it.

## Error reports

A report says what kind of error happened, where in the code, and in which version. It leaves out the error's message, all variables and everything about the request, because those can contain answers and email addresses. The full details are in Render's log for as long as Render keeps it.
