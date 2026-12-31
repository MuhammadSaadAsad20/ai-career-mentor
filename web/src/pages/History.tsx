import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router";
import type { InterviewStatus, InterviewSummary, ScoredInterview } from "../api";
import { PageTitle, RoomWindow, useDocumentTitle } from "../components/Layout";
import { Facts } from "../components/Results";
import { Trend } from "../components/Trend";
import { ButtonLink, CONTROL, LoadError, Loading } from "../components/ui";
import { PAGE_SIZE, useInterviews, useProgress } from "../queries";
import { Rings, Room } from "../room/Room";
import { CATEGORIES, formatScore } from "../rubric";
import { leftToday } from "./NewInterview";

const STATUSES: { value: InterviewStatus | ""; name: string }[] = [
  { value: "", name: "All" },
  { value: "in_progress", name: "In progress" },
  { value: "completed", name: "Finished" },
  { value: "cancelled", name: "Discarded" },
];

export function History() {
  const [search, setSearch] = useSearchParams();
  const page = Math.max(1, Math.floor(Number(search.get("page"))) || 1);
  const status = STATUSES.find(({ value }) => value === search.get("status"))?.value ?? "";
  const role = search.get("role") ?? "";
  const { data, error, refetch } = useInterviews(page, { status, role });
  const filtered = Boolean(status || role);

  if (error && !data) return <LoadError error={error} retry={refetch} />;
  if (!data) return <LoadingHistory />;
  if (data.total === 0 && !filtered) return <Empty />;

  /** The address holds the filters, so a reload and the Back button keep them. */
  const filter = (changes: Record<string, string>) => {
    const next = Object.fromEntries(Object.entries({ status, role, ...changes }).filter(([, value]) => value));
    setSearch(next, { replace: true, preventScrollReset: true });
  };
  const pageAt = (to: number) => {
    const query = new URLSearchParams(search);
    query.set("page", String(to));
    return `?${query}`;
  };
  const pages = Math.max(1, Math.ceil(data.total / PAGE_SIZE));
  return (
    <div className="wrap pb-20">
      <PageTitle title="Your interviews">
        <ButtonLink to="/interviews/new">New interview</ButtonLink>
      </PageTitle>
      {page === 1 && !filtered ? <Overview interviews={data.items} /> : null}
      <section>
        <h2 className="sr-only">All interviews</h2>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-4">
          <fieldset className="flex flex-wrap gap-1 rounded-3xl bg-track p-1">
            <legend className="sr-only">Show interviews</legend>
            {STATUSES.map(({ value, name }) => (
              <label
                key={name}
                className="flex min-h-10 cursor-pointer items-center rounded-full px-2.5 text-sm font-semibold transition-colors duration-200 sm:px-4 has-checked:bg-surface has-focus-visible:outline-3 has-focus-visible:outline-focus"
              >
                <input
                  type="radio"
                  name="status"
                  className="sr-only"
                  checked={status === value}
                  onChange={() => filter({ status: value })}
                />
                {name}
              </label>
            ))}
          </fieldset>
          <Search value={role} onChange={(text) => filter({ role: text })} />
        </div>
        <ul className="panel divide-y divide-line overflow-hidden">
          {data.items.map((interview) => (
            <Row key={interview.id} interview={interview} />
          ))}
          {data.items.length === 0 ? (
            <li className="p-6 text-soft">{filtered ? "No interview matches." : "There is nothing on this page."}</li>
          ) : null}
        </ul>
        {pages > 1 || page > 1 ? (
          <nav aria-label="Pages" className="mt-6 flex flex-wrap items-center gap-4">
            {page > 1 ? (
              <ButtonLink look="secondary" to={pageAt(Math.min(page - 1, pages))}>
                Newer
              </ButtonLink>
            ) : null}
            <span>
              Page {page} of {pages}
            </span>
            {page < pages ? (
              <ButtonLink look="secondary" to={pageAt(page + 1)}>
                Older
              </ButtonLink>
            ) : null}
          </nav>
        ) : null}
      </section>
    </div>
  );
}

function LoadingHistory() {
  useDocumentTitle("Your interviews");
  return (
    <>
      <h1 className="sr-only">Your interviews</h1>
      <Loading />
    </>
  );
}

function Search({ value, onChange }: { value: string; onChange: (text: string) => void }) {
  const [text, setText] = useState(value);
  useEffect(() => {
    if (text.trim() === value) return;
    const timer = setTimeout(() => onChange(text.trim()), 300);
    return () => clearTimeout(timer);
  }, [text, value]);
  return (
    <input
      type="search"
      aria-label="Search by role"
      placeholder="Search by role"
      maxLength={100}
      value={text}
      onChange={(event) => setText(event.target.value)}
      className={`${CONTROL} sm:w-72`}
    />
  );
}

function Overview({ interviews }: { interviews: InterviewSummary[] }) {
  const { data: progress } = useProgress();
  const running = interviews.find((interview) => interview.status === "in_progress");
  const latest = running ?? interviews.find((interview) => interview.overall_score !== null);
  if (!latest) return null;
  const answered = latest.question_scores.filter((score) => score !== null).length;
  return (
    <div className="mb-14 grid gap-5">
      <RoomWindow className="flex min-h-[36rem] items-end p-6 sm:min-h-[27rem] sm:items-center sm:p-10">
        {/* Ends higher on a phone, so that the text below does not cover the rings. */}
        <div className="absolute inset-0 max-sm:bottom-36">
          <Room scores={latest.question_scores} waiting={running ? latest.question_scores.indexOf(null) : null} />
          <div className="shade-side absolute inset-0 max-sm:hidden" />
          <div className="shade-ends absolute inset-0 sm:hidden" />
        </div>
        <div className="arrive relative grid max-w-md justify-items-start gap-5">
          <p className="text-soft">{running ? "Interview in progress" : "Your latest interview"}</p>
          <p className="wide text-3xl wrap-anywhere sm:text-4xl">{latest.role}</p>
          {running ? (
            <p className="text-lg">{answered} of 5 answers have a score.</p>
          ) : (
            <p>
              <span className="wide text-7xl">{formatScore(latest.overall_score!)}</span>{" "}
              <span className="ml-1 text-soft">out of 10</span>
            </p>
          )}
          <ButtonLink to={`/interviews/${latest.id}`}>{running ? "Continue interview" : "Read the feedback"}</ButtonLink>
          {progress ? <p className="text-sm text-soft">{leftToday(progress.interviews_left_today)}</p> : null}
        </div>
      </RoomWindow>
      {progress?.scored.length ? (
        <div className="grid gap-5 lg:grid-cols-[3fr_2fr]">
          <Trend scored={progress.scored} />
          <Focus scored={progress.scored.slice(-5)} />
        </div>
      ) : null}
    </div>
  );
}

/** Averages over the latest interviews, with the weakest category first. */
function Focus({ scored }: { scored: ScoredInterview[] }) {
  const averages = CATEGORIES.map((category) => ({
    ...category,
    score: scored.reduce((sum, interview) => sum + interview[category.key], 0) / scored.length,
  })).toSorted((a, b) => a.score - b.score);
  const weakest = averages[0]!;
  return (
    <section className="panel p-5 sm:p-8">
      <h2 className="wide text-2xl">Practise next: {weakest.name.toLowerCase()}</h2>
      <p className="mt-3 text-soft">
        Ask yourself before you submit: {weakest.asks.toLowerCase()}
      </p>
      <ul className="mt-6 grid gap-3.5">
        {averages.map(({ key, name, score }) => (
          <li key={key}>
            <span className="flex justify-between gap-4 text-sm">
              {name}
              <span className="font-semibold tabular-nums">
                {formatScore(Math.round(score * 10) / 10)}
                <span className="sr-only"> out of 10</span>
              </span>
            </span>
            <span aria-hidden className="mt-1.5 block h-2 overflow-hidden rounded-full bg-track">
              <span className="bar block h-full rounded-full bg-bar" style={{ transform: `scaleX(${score / 10})` }} />
            </span>
          </li>
        ))}
      </ul>
      <p className="mt-5 text-sm text-soft">
        {scored.length === 1 ? "From your one scored interview." : `Averages of your latest ${scored.length} scored interviews.`}
      </p>
    </section>
  );
}

function Empty() {
  useDocumentTitle("Your interviews");
  return (
    <div className="wrap py-6">
      <h1 className="sr-only">Your interviews</h1>
      <RoomWindow className="flex min-h-[calc(100dvh-13rem)] items-end p-6 sm:items-center sm:p-12">
        <Room scores={[null, null, null, null, null]} waiting={0} />
        <div className="shade-side absolute inset-0 max-sm:hidden" />
        <div className="arrive relative max-w-md">
          <h2 className="wide text-4xl sm:text-5xl">No interviews yet</h2>
          <p className="mt-5 text-lg text-soft">
            Pick a role and answer five questions. If you want to know what to expect first, read the{" "}
            <Link to="/sample" className="link text-ink">
              sample interview
            </Link>
            .
          </p>
          <ButtonLink to="/interviews/new" className="mt-7">
            Start your first interview
          </ButtonLink>
        </div>
      </RoomWindow>
    </div>
  );
}

function Row({ interview }: { interview: InterviewSummary }) {
  return (
    <li className="relative flex items-center gap-4 px-4 py-4 transition-colors duration-200 hover:bg-raised sm:gap-6 sm:px-6">
      <Rings scores={interview.question_scores} className="h-9 w-auto shrink-0 sm:h-12" />
      <div className="min-w-0 flex-1">
        <h3 className="text-lg leading-snug font-semibold wrap-anywhere">
          {/* The whole row can be clicked, but only the name is read out as the link. */}
          <Link to={`/interviews/${interview.id}`} viewTransition className="after:absolute after:inset-0">
            {interview.role}
          </Link>
        </h3>
        <p className="mt-0.5 text-sm text-soft">
          <Facts interview={interview} />
        </p>
      </div>
      <Outcome interview={interview} />
    </li>
  );
}

function Outcome({ interview }: { interview: InterviewSummary }) {
  if (interview.status === "in_progress") {
    return <span className="shrink-0 rounded-full bg-action px-2.5 py-1 text-xs font-semibold sm:px-3 sm:text-sm text-on-action">In progress</span>;
  }
  const score = interview.overall_score ?? interview.legacy_score;
  if (interview.status === "cancelled" || score === null) {
    return <span className="shrink-0 text-sm text-soft">No score</span>;
  }
  return (
    <span className="shrink-0 text-right">
      <span className="wide block text-3xl">
        {formatScore(score)}
        <span className="sr-only"> out of 10</span>
      </span>
      {interview.overall_score === null ? <span className="text-xs text-soft">Older scoring</span> : null}
    </span>
  );
}
