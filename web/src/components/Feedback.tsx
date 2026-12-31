import type { Evaluation, Question } from "../api";
import { ScoreBlock } from "./ScoreBlock";

function Points({ title, points }: { title: string; points: string[] }) {
  if (!points.length) return null;
  return (
    <section>
      <h4 className="mb-1.5 font-bold">{title}</h4>
      <ul className="grid list-[circle] gap-1.5 pl-5 marker:text-soft">
        {points.map((point, index) => (
          <li key={index} className="written">
            {point}
          </li>
        ))}
      </ul>
    </section>
  );
}

export function Feedback({ evaluation, rubricVersion }: { evaluation: Evaluation; rubricVersion: number | null }) {
  return (
    <div className="@container">
      <div className="grid items-start gap-x-12 gap-y-8 @4xl:grid-cols-2">
        <div>
          <ScoreBlock
            scores={evaluation}
            rubricVersion={rubricVersion}
            overall={rubricVersion === null ? undefined : evaluation.score}
          />
          {evaluation.evaluator_certainty === "low" ? (
            <p className="mt-3 text-sm text-soft">The evaluator was not sure of this assessment. Judge it for yourself.</p>
          ) : null}
        </div>
        <div className="grid max-w-prose gap-6">
          <Points title="What worked" points={evaluation.strengths} />
          <Points title="What to improve" points={evaluation.improvements} />
        </div>
        {evaluation.better_answer ? (
          <details className="group max-w-prose @4xl:col-span-2">
            <summary className="link inline-flex min-h-11 items-center font-semibold">Show a stronger answer</summary>
            <p className="written mt-2">{evaluation.better_answer}</p>
          </details>
        ) : null}
      </div>
    </div>
  );
}

export function AnswerText({ text }: { text: string }) {
  return (
    <section className="max-w-prose">
      <h4 className="mb-1.5 font-bold">Answer</h4>
      <p className="written">{text}</p>
    </section>
  );
}

/** Every question of a finished interview, or of the sample. */
export function QuestionResults({ questions, rubricVersion }: { questions: Question[]; rubricVersion: number | null }) {
  return (
    <ol className="grid gap-14">
      {questions.map((question) => (
        <li key={question.id} className="border-t border-line pt-8">
          <h3 className="mb-6 max-w-[44rem] font-voice text-xl leading-snug sm:text-2xl">
            <span className="mb-1 block font-sans text-sm font-semibold text-soft">Question {question.question_number}</span>
            <span className="written">{question.question_text}</span>
          </h3>
          {question.answer ? (
            <div className="grid gap-8">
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
