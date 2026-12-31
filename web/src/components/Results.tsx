import type { ReactNode } from "react";
import type { Interview, InterviewSummary } from "../api";
import { Room } from "../room/Room";
import { CATEGORIES, averageScores, formatScore } from "../rubric";
import { QuestionResults, RingColour } from "./Feedback";
import { PageTitle, RoomWindow } from "./Layout";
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
  danger,
}: {
  interview: Interview;
  title: string;
  notice?: string;
  actions?: ReactNode;
  /** At the end of the page, away from what is used often. */
  danger?: ReactNode;
}) {
  return (
    <div className="wrap pb-20">
      <PageTitle title={title}>
        <div className="no-print flex flex-wrap gap-3">{actions}</div>
      </PageTitle>
      {notice ? <p className="mb-6 max-w-prose text-soft">{notice}</p> : null}
      <Summary interview={interview} />
      {interview.overall_score === null ? null : (
        <div className="mt-5 grid gap-5 lg:grid-cols-[3fr_2fr]">
          <section className="panel p-5 sm:p-9">
            <h2 className="wide mb-6 text-2xl">Average for each category</h2>
            <ScoreBlock scores={averageScores(interview.questions)} rubricVersion={interview.rubric_version} overall={interview.overall_score} />
          </section>
          <WorkOn interview={interview} />
        </div>
      )}
      {interview.questions.length ? (
        <section className="mt-16">
          <h2 className="wide mb-7 text-3xl">Questions and feedback</h2>
          <QuestionResults questions={interview.questions} rubricVersion={interview.rubric_version} />
        </section>
      ) : (
        <p className="mt-10 text-soft">No questions were saved for this interview.</p>
      )}
      {danger ? <div className="no-print mt-12">{danger}</div> : null}
    </div>
  );
}

/** The first advice from each of the three weakest answers. */
function WorkOn({ interview }: { interview: Interview }) {
  const advice = interview.questions
    .flatMap(({ question_number: number, answer }) => {
      const evaluation = answer?.evaluation;
      const text = evaluation?.improvements[0];
      return evaluation && text ? [{ number, text, score: evaluation.score }] : [];
    })
    .toSorted((a, b) => a.score - b.score)
    .slice(0, 3);
  if (!advice.length) return null;
  return (
    <section className="panel p-5 sm:p-9">
      <h2 className="wide mb-6 text-2xl">Work on this first</h2>
      <ul className="grid gap-5">
        {advice.map(({ number, text }) => (
          <li key={number}>
            <a href={`#question-${number}`} className="link mb-1 inline-flex items-center gap-2 text-sm font-semibold">
              <RingColour number={number} /> Question {number}
            </a>
            <p className="written">{text}</p>
          </li>
        ))}
      </ul>
    </section>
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
            <p className="wide text-4xl">{formatScore(legacy)} out of 10</p>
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
    <RoomWindow className="flex min-h-[40rem] sm:min-h-[min(38rem,72svh)] print:min-h-0">
      <Room scores={interview.question_scores} />
      <div className="shade-side absolute inset-0 max-sm:hidden" />
      <div className="shade-ends absolute inset-0 sm:hidden" />
      <section aria-label="Overall result" className="relative flex w-full flex-col justify-between gap-10 p-6 sm:p-10">
        <div className="arrive">
          {facts}
          <p className="mt-3">
            <span className="wide text-8xl sm:text-9xl">{formatScore(overall)}</span>{" "}
            <span className="ml-2 text-lg text-soft">out of 10</span>
          </p>
        </div>
        <div className="sm:max-w-md">
          <p className="mb-6 text-lg">
            {allEqual ? null : (
              <>
                <strong className="font-semibold">{lowest.name}</strong> was your lowest category, so start there.{" "}
              </>
            )}
            {skipped ? `${skipped === 1 ? "1 skipped question does" : `${skipped} skipped questions do`} not count.` : null}
          </p>
          <ul aria-label="Score of each question" className="grid grid-cols-5 gap-1.5">
            {questions.map((question) => (
              <li key={question.id}>
                <a
                  href={`#question-${question.question_number}`}
                  className="grid min-h-14 content-center justify-items-center rounded-xl bg-surface/85 px-1 py-2 text-center transition-colors duration-200 hover:bg-raised"
                >
                  <span className="flex items-center gap-1.5 text-xs text-soft">
                    <RingColour number={question.question_number} />
                    <span>
                      <span className="sr-only">Question</span> {question.question_number}
                    </span>
                  </span>
                  <span className="font-semibold">
                    {question.answer?.evaluation ? formatScore(question.answer.evaluation.score) : <span className="text-xs font-normal">{question.skipped ? "Skipped" : "No score"}</span>}
                  </span>
                </a>
              </li>
            ))}
          </ul>
        </div>
      </section>
    </RoomWindow>
  );
}
