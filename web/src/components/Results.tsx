import type { ReactNode } from "react";
import type { Interview, InterviewSummary } from "../api";
import { CATEGORIES, averageScores, formatScore } from "../rubric";
import { QuestionResults } from "./Feedback";
import { PageTitle } from "./Layout";
import { ScoreBlock } from "./ScoreBlock";

const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: "long" });

export function Facts({ interview }: { interview: InterviewSummary }) {
  const years = interview.experience === 1 ? "1 year" : `${interview.experience} years`;
  return (
    <>
      {interview.level} ({years}), {interview.difficulty.toLowerCase()} difficulty,{" "}
      <time dateTime={interview.created_at}>{dateFormat.format(new Date(interview.created_at))}</time>
    </>
  );
}

export function InterviewResults({
  interview,
  title,
  notice,
  actions,
}: {
  interview: Interview;
  title: string;
  notice?: string;
  actions?: ReactNode;
}) {
  return (
    <>
      <PageTitle title={title}>
        <div className="flex flex-wrap gap-3">{actions}</div>
      </PageTitle>
      {notice ? <p className="mb-8 max-w-prose rounded-lg bg-track px-4 py-3">{notice}</p> : null}
      <Summary interview={interview} />
      {interview.questions.length ? (
        <section className="mt-16">
          <h2 className="mb-6 text-2xl font-bold">Questions and feedback</h2>
          <QuestionResults questions={interview.questions} rubricVersion={interview.rubric_version} />
        </section>
      ) : (
        <p className="mt-10 text-soft">No questions were saved for this interview.</p>
      )}
    </>
  );
}

function Summary({ interview }: { interview: Interview }) {
  const { overall_score: overall, legacy_score: legacy, questions } = interview;
  const facts = (
    <p className="text-soft">
      {interview.id === 0 ? `${interview.role}. ` : null}
      <Facts interview={interview} />
    </p>
  );

  if (overall === null) {
    return (
      <div className="grid max-w-prose gap-4">
        {facts}
        {legacy !== null ? (
          <>
            <p className="text-3xl font-bold">{formatScore(legacy)} out of 10</p>
            <p>
              This score comes from an older way of scoring, before the five weighted categories. You cannot compare it
              with newer scores.
            </p>
          </>
        ) : (
          <p>This interview was discarded or ended before any answer was evaluated, so it has no score.</p>
        )}
      </div>
    );
  }

  const averages = averageScores(questions);
  const skipped = questions.filter((question) => question.status === "skipped").length;
  const ranked = CATEGORIES.toSorted((a, b) => (averages[a.key] ?? 0) - (averages[b.key] ?? 0));
  const lowest = ranked[0]!;
  const allEqual = averages[lowest.key] === averages[ranked.at(-1)!.key];
  return (
    <section aria-label="Overall result" className="grid items-center gap-x-14 gap-y-10 lg:grid-cols-[2fr_3fr]">
      <div className="grid gap-4">
        {facts}
        <p>
          <span className="text-7xl leading-none font-extrabold tracking-tight">{formatScore(overall)}</span>{" "}
          <span className="text-lg text-soft">out of 10</span>
        </p>
        <p className="max-w-prose">
          {allEqual ? null : (
            <>
              <span className="marked font-semibold">{lowest.name}</span> was your lowest category, so start there.{" "}
            </>
          )}
          {skipped ? `${skipped === 1 ? "1 skipped question does" : `${skipped} skipped questions do`} not count.` : null}
        </p>
      </div>
      <div>
        <h2 className="mb-3 font-bold">Average for each category</h2>
        <ScoreBlock scores={averages} rubricVersion={interview.rubric_version} overall={overall} />
      </div>
    </section>
  );
}
