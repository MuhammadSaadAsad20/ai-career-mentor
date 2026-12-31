import type { Evaluation, Question } from "../api";
import { RINGS } from "../room/lights";
import { formatScore } from "../rubric";
import { ScoreBlock } from "./ScoreBlock";

function Points({ title, points, sign }: { title: string; points: string[]; sign: "+" | "→" }) {
  if (!points.length) return null;
  return (
    <section>
      <h4 className="mb-2.5 font-semibold">{title}</h4>
      <ul className="grid gap-2.5">
        {points.map((point, index) => (
          <li key={index} className="grid grid-cols-[1.5rem_1fr]">
            <span aria-hidden className="font-semibold text-soft">
              {sign}
            </span>
            <span className="written">{point}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}

export function Feedback({ evaluation, rubricVersion }: { evaluation: Evaluation; rubricVersion: number | null }) {
  return (
    <div className="@container">
      <div className="grid items-start gap-x-12 gap-y-8 @3xl:grid-cols-[1.1fr_1fr]">
        <div>
          {rubricVersion === null ? null : (
            <p className="mb-5">
              <span className="wide text-6xl">{formatScore(evaluation.score)}</span>{" "}
              <span className="ml-1 text-soft">out of 10</span>
            </p>
          )}
          <ScoreBlock scores={evaluation} rubricVersion={rubricVersion} />
          {evaluation.evaluator_certainty === "low" ? (
            <p className="mt-3 text-sm text-soft">The evaluator was not sure of this assessment. Judge it for yourself.</p>
          ) : null}
        </div>
        <div className="grid max-w-prose gap-7">
          <Points title="What worked" points={evaluation.strengths} sign="+" />
          <Points title="What to improve" points={evaluation.improvements} sign="→" />
        </div>
        {evaluation.better_answer ? (
          <details className="group rounded-panel bg-raised px-5 py-2 @3xl:col-span-2">
            <summary className="flex min-h-11 items-center justify-between gap-4 font-semibold">
              Show a stronger answer
              <span aria-hidden className="text-xl transition-transform duration-200 group-open:rotate-45">
                +
              </span>
            </summary>
            <p className="written max-w-prose pt-1 pb-4">{evaluation.better_answer}</p>
          </details>
        ) : null}
      </div>
    </div>
  );
}

export function AnswerText({ text, heading: Heading = "h4" }: { text: string; heading?: "h3" | "h4" }) {
  return (
    <section className="max-w-prose">
      <Heading className="mb-2 font-semibold">Answer</Heading>
      <p className="written text-soft">{text}</p>
    </section>
  );
}

/** The colour that a question's ring has in the room. */
export function RingColour({ number }: { number: number }) {
  return (
    <span
      aria-hidden
      className="inline-block h-2.5 w-4.5 shrink-0 rounded-[50%] ring-1 ring-ink/25"
      style={{ background: RINGS[number - 1] }}
    />
  );
}

/** Every question of a finished interview, or of the sample. */
export function QuestionResults({ questions, rubricVersion }: { questions: Question[]; rubricVersion: number | null }) {
  return (
    <ol className="grid gap-5">
      {questions.map((question) => (
        <li key={question.id} id={`question-${question.question_number}`} className="panel scroll-mt-5 p-5 sm:p-9">
          <h3 className="mb-6 max-w-[48rem] text-xl leading-snug font-semibold sm:text-2xl">
            <span className="mb-2.5 flex items-center gap-2.5 text-sm text-soft">
              <RingColour number={question.question_number} /> Question {question.question_number}
            </span>
            <span className="written">{question.question_text}</span>
          </h3>
          {question.answer ? (
            <div className="grid gap-9">
              <AnswerText text={question.answer.answer_text} />
              {question.answer.evaluation ? (
                <Feedback evaluation={question.answer.evaluation} rubricVersion={rubricVersion} />
              ) : (
                <p className="text-soft">This answer was not evaluated.</p>
              )}
            </div>
          ) : (
            <p className="text-soft">
              {question.skipped ? "Skipped. It does not affect your score." : "Not answered."}
            </p>
          )}
        </li>
      ))}
    </ol>
  );
}
