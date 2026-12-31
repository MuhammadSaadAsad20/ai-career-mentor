import { useEffect, useId, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router";
import { type Interview, type Question, api } from "../api";
import { AnswerText, Feedback } from "../components/Feedback";
import { useDocumentTitle } from "../components/Layout";
import { Facts } from "../components/Results";
import { Button, CONTROL, Dialog, ErrorNotice } from "../components/ui";
import { readDraft, saveDraft } from "../drafts";
import { useInterviewChange } from "../queries";
import { formatScore } from "../rubric";

const MAX_LENGTH = 10_000;

export function LiveInterview({
  interview,
  onAnswer,
  onFinish,
}: {
  interview: Interview;
  onAnswer: () => void;
  onFinish: () => void;
}) {
  useDocumentTitle(interview.role);
  const [search, setSearch] = useSearchParams();
  const [ending, setEnding] = useState(false);
  const { questions } = interview;

  // The address holds the chosen question, so the Back button and a reload keep the place.
  const firstOpen = questions.find((question) => question.status === "unanswered") ?? questions[0];
  const chosen = questions.find((question) => question.question_number === Number(search.get("question"))) ?? firstOpen;

  // Kept here rather than in the question, so that looking at another one does not lose it.
  const submit = useInterviewChange(({ id, text }: { id: number; text: string }) => api.answer(interview.id, id, text));
  const retry = useInterviewChange((id: number) => api.retryEvaluation(interview.id, id));

  if (!chosen) return <p className="py-12">This interview has no questions.</p>;
  const next =
    questions.find((q) => q.status === "unanswered" && q.question_number > chosen.question_number) ??
    questions.find((q) => q.status === "unanswered" && q.id !== chosen.id);
  const show = (question: Question) => setSearch({ question: String(question.question_number) });
  const submittingId = submit.isPending ? submit.variables.id : null;

  return (
    <div className="grid gap-x-14 gap-y-8 pt-8 lg:grid-cols-[17rem_1fr] lg:pt-12">
      <aside className="lg:sticky lg:top-8 lg:self-start">
        <h1 className="text-xl leading-tight font-bold wrap-anywhere">{interview.role}</h1>
        <p className="mt-1 text-sm text-soft">
          <Facts interview={interview} />
        </p>
        <nav aria-label="Questions" className="mt-5">
          <ol className="grid grid-cols-5 gap-2 lg:grid-cols-1 lg:gap-1">
            {questions.map((question) => (
              <li key={question.id}>
                <button
                  type="button"
                  aria-current={question.id === chosen.id ? "step" : undefined}
                  onClick={() => show(question)}
                  className="flex min-h-11 w-full items-center justify-between gap-2 rounded-lg px-2 py-2 text-left hover:bg-track aria-[current=step]:bg-mark aria-[current=step]:font-semibold max-lg:flex-col max-lg:justify-center max-lg:gap-0 max-lg:bg-surface max-lg:ring-1 max-lg:ring-line lg:px-3"
                >
                  <span>
                    <span className="max-lg:sr-only">Question</span> {question.question_number}
                  </span>
                  <Status question={question} submitting={question.id === submittingId} />
                </button>
              </li>
            ))}
          </ol>
        </nav>
        {interview.status === "in_progress" ? (
          <Button look="secondary" className="mt-5 max-lg:hidden" onClick={() => setEnding(true)}>
            End interview
          </Button>
        ) : null}
      </aside>

      <article key={chosen.id} className="min-w-0">
        <h2 className="max-w-[46rem] font-voice text-2xl leading-snug sm:text-[1.9rem]">
          <span className="mb-2 block font-sans text-sm font-semibold text-soft">
            Question {chosen.question_number} of {questions.length}
          </span>
          <span className="written">{chosen.question_text}</span>
        </h2>
        <div className="mt-7 grid gap-8">
          {chosen.answer ? (
            <>
              <AnswerText text={chosen.answer.answer_text} />
              {chosen.answer.evaluation ? (
                <FreshFeedback fresh={submit.isSuccess && submit.variables.id === chosen.id}>
                  <Feedback evaluation={chosen.answer.evaluation} rubricVersion={interview.rubric_version} />
                </FreshFeedback>
              ) : (
                <div role="status" className="grid max-w-prose justify-items-start gap-4 rounded-lg bg-track p-5">
                  <p>
                    <strong>Your answer is saved, but it has no feedback yet.</strong> The AI service may have been
                    busy. You can carry on and come back to this question.
                  </p>
                  {retry.variables === chosen.id ? <ErrorNotice error={retry.error} /> : null}
                  <Button look="secondary" busy={retry.isPending} onClick={() => retry.mutate(chosen.id)}>
                    {retry.isPending ? "Evaluating…" : "Try the evaluation again"}
                  </Button>
                </div>
              )}
              <div>
                {next ? (
                  <Button onClick={() => show(next)}>Go to question {next.question_number}</Button>
                ) : interview.status === "in_progress" ? null : (
                  <Button onClick={onFinish}>See your results</Button>
                )}
              </div>
            </>
          ) : chosen.skipped ? (
            <p className="text-soft">You skipped this question when you ended the interview.</p>
          ) : (
            <AnswerForm
              question={chosen}
              submitting={chosen.id === submittingId}
              blocked={submit.isPending}
              error={submit.variables?.id === chosen.id ? submit.error : null}
              onSubmit={(text) => {
                onAnswer();
                // Otherwise the page would move on to the next open question before the feedback.
                setSearch({ question: String(chosen.question_number) }, { replace: true, preventScrollReset: true });
                submit.mutate({ id: chosen.id, text }, { onSuccess: () => saveDraft(chosen.id, "") });
              }}
            />
          )}
        </div>
        {interview.status === "in_progress" ? (
          <Button look="secondary" className="mt-12 lg:hidden" onClick={() => setEnding(true)}>
            End interview
          </Button>
        ) : null}
      </article>
      {ending ? <EndDialog interview={interview} onClose={() => setEnding(false)} onEnd={onFinish} /> : null}
    </div>
  );
}

function Status({ question, submitting }: { question: Question; submitting: boolean }) {
  const score = question.answer?.evaluation?.score;
  const text = submitting
    ? "Evaluating…"
    : score !== undefined
      ? formatScore(score)
      : { unanswered: "To do", skipped: "Skipped", pending_evaluation: "No feedback", evaluated: "" }[question.status];
  return (
    <span className="text-sm max-lg:text-center max-lg:text-xs max-lg:leading-tight">
      {score !== undefined ? <span className="sr-only">Score </span> : null}
      {text}
    </span>
  );
}

/** Feedback that just arrived gets the focus, so a screen reader and a small screen go to it. */
function FreshFeedback({ fresh, children }: { fresh: boolean; children: React.ReactNode }) {
  const ref = useRef<HTMLElement>(null);
  useEffect(() => {
    if (fresh) ref.current?.focus();
  }, [fresh]);
  return (
    <section ref={ref} tabIndex={-1} aria-label="Feedback" className="scroll-mt-6 outline-none">
      <h3 className="mb-5 text-2xl font-bold">Feedback</h3>
      {children}
    </section>
  );
}

function AnswerForm({
  question,
  submitting,
  blocked,
  error,
  onSubmit,
}: {
  question: Question;
  submitting: boolean;
  blocked: boolean;
  error: Error | null;
  onSubmit: (text: string) => void;
}) {
  const id = useId();
  const [text, setText] = useState(() => readDraft(question.id));
  const empty = !text.trim();
  const left = MAX_LENGTH - text.length;
  return (
    <form
      className="grid max-w-[46rem] gap-4"
      onSubmit={(event) => {
        event.preventDefault();
        if (!empty && !blocked) onSubmit(text);
      }}
    >
      <label htmlFor={id} className="font-semibold">
        Your answer
      </label>
      <textarea
        id={id}
        name="answer"
        required
        rows={12}
        maxLength={MAX_LENGTH}
        readOnly={submitting}
        value={text}
        aria-describedby={`${id}-hint`}
        placeholder="Explain it as you would to an interviewer…"
        onChange={(event) => {
          setText(event.target.value);
          saveDraft(question.id, event.target.value);
        }}
        className={`${CONTROL} min-h-52 resize-y p-4 leading-[1.45] read-only:opacity-70`}
      />
      <p id={`${id}-hint`} className="text-sm text-soft">
        {left < 1000
          ? `${left.toLocaleString()} characters left.`
          : "Your draft is kept in this browser until you submit it."}
      </p>
      <ErrorNotice error={error} />
      <div className="flex flex-wrap items-center gap-4">
        <Button type="submit" busy={submitting} disabled={blocked}>
          {submitting ? "Evaluating…" : "Submit final answer"}
        </Button>
        <p role="status" className="text-sm text-soft">
          {submitting
            ? "Feedback can take up to a minute."
            : blocked
              ? "Wait until your other answer is evaluated."
              : ""}
        </p>
      </div>
    </form>
  );
}

function EndDialog({ interview, onClose, onEnd }: { interview: Interview; onClose: () => void; onEnd: () => void }) {
  const navigate = useNavigate();
  const end = useInterviewChange(() => api.endInterview(interview.id));
  const discard = useInterviewChange(() => api.cancelInterview(interview.id));
  const answered = interview.questions.filter((question) => question.answer).length;
  const pending = interview.questions.some((question) => question.status === "pending_evaluation");
  const open = interview.questions.filter((question) => question.status === "unanswered").length;
  const busy = end.isPending || discard.isPending;
  return (
    <Dialog title="End this interview?" onClose={onClose}>
      <div className="grid gap-3">
        {answered && open ? (
          <p>
            Your score will come from the {answered === 1 ? "one question" : `${answered} questions`} you answered.
            Skipped questions do not count against you.
          </p>
        ) : null}
        {answered && pending ? (
          <p>An answer still has no feedback. The interview gets its score once that answer is evaluated.</p>
        ) : null}
        <p>
          {answered ? "Or discard it, and it gets no score." : "You have not answered anything, so it gets no score."}{" "}
          Either way it counts towards today’s limit. To come back later, just close this page.
        </p>
        <ErrorNotice error={end.error ?? discard.error} />
      </div>
      <div className="mt-6 flex flex-wrap justify-end gap-3">
        <Button look="secondary" disabled={busy} onClick={onClose}>
          Keep going
        </Button>
        <Button
          look="danger"
          busy={discard.isPending}
          disabled={busy}
          onClick={() => discard.mutate(undefined, { onSuccess: () => navigate("/interviews") })}
        >
          Discard
        </Button>
        {answered && open ? (
          <Button
            busy={end.isPending}
            disabled={busy}
            onClick={() =>
              end.mutate(undefined, {
                onSuccess: () => {
                  onEnd();
                  onClose();
                },
              })
            }
          >
            End and score
          </Button>
        ) : null}
      </div>
    </Dialog>
  );
}
