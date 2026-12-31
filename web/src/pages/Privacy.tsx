import type { ReactNode } from "react";
import { Link } from "react-router";
import { PageTitle } from "../components/Layout";
import { ErrorNotice, Section } from "../components/ui";
import { useSite } from "../queries";
import retention from "../retention.json"; // A backend test compares it with what the server does.

/** Every statement here describes the code. Change both together. */
export function Privacy() {
  return (
    <div className="wrap max-w-5xl pb-20">
      <PageTitle title="Privacy" />
      <p className="mb-10 max-w-prose text-xl">
        We keep your interviews so that you can come back to them, and we send your answers to OpenAI to get feedback.
        We add no ads, no analytics and no tracking.
      </p>
      <div className="panel divide-y divide-line">
        <Section title="What we store">
          <List>
            <li>Your name, your email address, and your password in a form that cannot be turned back into it.</li>
            <li>
              Your interviews: the role, your experience, the difficulty, the questions, your answers, the scores and
              the feedback.
            </li>
            <li>When you logged in, and roughly when you last used that login.</li>
            <li>When we asked the AI something for you, and what it cost. This does not include any text.</li>
            <li>
              How often somebody tried to log in or asked for an email. We count this by email address and network
              address, both in a scrambled form, to stop abuse.
            </li>
          </List>
        </Section>
        <Section title="How long we keep it">
          <List>
            <li>Your account and your interviews: until you delete them.</li>
            <li>An account whose email address was never confirmed: {days(retention.unconfirmed_account_days)}.</li>
            <li>
              A login: {days(retention.login_days)}, or {days(retention.unused_login_days)} without use.
            </li>
            <li>Counted attempts: {days(retention.attempt_days)}.</li>
            <li>Backups: up to three months. Something you delete can stay in them for that long.</li>
            <li>
              The server’s log: up to 30 days. It lists the pages and searches that were requested, and can include
              network addresses. We leave out your answers, name and email address, but the details of an unexpected
              error can contain something you sent.
            </li>
          </List>
          <p>A job removes what has expired every night.</p>
        </Section>
        <Section title="How to delete it">
          <p>
            Open an interview to delete it. To delete your account with everything in it, open{" "}
            <Link to="/settings" className="link">
              Settings
            </Link>
            . Both take effect immediately and cannot be undone. We then keep only what your interviews cost, with
            nothing that connects it to you, and the counts, backups and log above until they expire.
          </p>
        </Section>
        <Section title="Who else receives it">
          <dl className="grid gap-5">
            <Receiver name="OpenAI" link="https://developers.openai.com/api/docs/guides/your-data">
              Writes the questions and the feedback. It receives your role, level and difficulty, the questions and your
              answers. We do not send your name or email address, so do not write them in an answer. OpenAI says that it
              does not train its models with this, and that it can keep it for up to 30 days to detect abuse.
            </Receiver>
            <Receiver name="Resend" link="https://resend.com/legal/privacy-policy">
              Delivers our emails. It receives your email address and the message.
            </Receiver>
            <Receiver name="Render" link="https://render.com/privacy">
              Runs this website and its database, in Frankfurt, Germany. Your network address passes through it with
              every request.
            </Receiver>
            <Receiver name="Sentry" link="https://sentry.io/privacy/">
              Can tell us when something breaks. It receives the kind of error and the place in our code, without
              anything about you.
            </Receiver>
          </dl>
          <p>We do not sell your data.</p>
        </Section>
        <Section title="In your browser">
          <List>
            <li>One cookie that keeps you logged in.</li>
            <li>Answers you have not submitted yet. Submitting them or logging out removes them.</li>
            <li>Your choice between light and dark.</li>
          </List>
        </Section>
        <Section title="Questions">
          <Contact />
        </Section>
      </div>
    </div>
  );
}

function Contact() {
  const { data: site, error } = useSite();
  if (error) return <ErrorNotice error={error} />;
  if (!site) return <p className="text-soft">Loading the address…</p>;
  if (!site.contact_email) return <p>Ask the person who runs this copy of AI Career Mentor.</p>;
  return (
    <p>
      Write to{" "}
      <a href={`mailto:${site.contact_email}`} className="link wrap-anywhere">
        {site.contact_email}
      </a>{" "}
      to ask what we store about you, or to have it corrected or deleted.
    </p>
  );
}

function List({ children }: { children: ReactNode }) {
  return <ul className="grid list-disc gap-2.5 pl-5 marker:text-soft">{children}</ul>;
}

function Receiver({ name, link, children }: { name: string; link: string; children: ReactNode }) {
  return (
    <div>
      <dt className="font-semibold">{name}</dt>
      <dd className="mt-1">
        {children}{" "}
        <a href={link} className="link whitespace-nowrap">
          {name}’s privacy page
        </a>
      </dd>
    </div>
  );
}

function days(count: number): string {
  return count === 1 ? "1 day" : `${count} days`;
}
