import { useEffect, useId, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router";
import { type Interview, type Question, api } from "../api";
import { AnswerText, Feedback, RingColour } from "../components/Feedback";
import { RoomWindow, useDocumentTitle } from "../components/Layout";
import { Facts } from "../components/Results";
import { Button, CONTROL, Dialog, ErrorNotice } from "../components/ui";
import { readDraft, saveDraft } from "../drafts";
import { useInterviewChange } from "../queries";
import { Room } from "../room/Room";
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
  // The ring that breathes: an answer being evaluated, or else the question on the screen.
  const waiting =
    questions.find((q) => q.id === submittingId) ?? (chosen.status === "unanswered" ? chosen : undefined);

  return (
    <div className="wrap grid gap-x-14 gap-y-8 py-4 sm:py-6 lg:grid-cols-[2fr_3fr]">
      <RoomWindow className="flex min-h-72 flex-col justify-between gap-24 p-4 sm:p-6 lg:sticky lg:top-6 lg:h-[calc(100dvh-7.5rem)] lg:min-h-[32rem] lg:self-start">
        <Room
          scores={questions.map((question) => question.answer?.evaluation?.score ?? null)}
          waiting={waiting ? waiting.question_number - 1 : null}
        />
        <div className="shade-ends absolute inset-0" />
        <div className="relative flex items-start justify-between gap-4">
          <div>
            <h1 className="wide text-2xl wrap-anywhere">{interview.role}</h1>
            <p className="mt-2 text-sm text-soft">
              <Facts interview={interview} />
            </p>
          </div>
          {interview.status === "in_progress" ? (
            <Button look="secondary" className="shrink-0 bg-page/60 text-sm max-sm:px-4" onClick={() => setEnding(true)}>
              End interview
            </Button>
          ) : null}
        </div>
        <nav aria-label="Questions" className="relative">
          <ol className="grid grid-cols-5 gap-1.5">
            {questions.map((question) => (
              <li key={question.id}>
                <button
                  type="button"
                  aria-current={question.id === chosen.id ? "step" : undefined}
                  onClick={() => show(question)}
                  className="group grid min-h-16 w-full content-center justify-items-center gap-0.5 rounded-xl bg-surface/85 px-1 py-2 text-center transition-colors duration-200 hover:bg-raised aria-[current=step]:bg-ink aria-[current=step]:text-page"
                >
                  <span className="flex items-center gap-1.5 text-sm font-semibold">
                    <RingColour number={question.question_number} />
                    <span>
                      <span className="sr-only">Question</span> {question.question_number}
                    </span>
                  </span>
                  <Status question={question} submitting={question.id === submittingId} />
                </button>
              </li>
            ))}
          </ol>
        </nav>
      </RoomWindow>

      <article key={chosen.id} className="arrive min-w-0 pb-10 lg:pt-4">
        <h2 className="max-w-[46rem] text-[1.6rem] leading-[1.22] font-semibold tracking-[-0.015em] sm:text-[2.1rem]">
          <span className="mb-4 block text-sm tracking-normal text-soft">
            Question {chosen.question_number} of {questions.length}
          </span>
          <span className="written">{chosen.question_text}</span>
        </h2>
        <Listen text={chosen.question_text} />
        <div className="mt-7 grid gap-8">
          {chosen.answer ? (
            <>
              <AnswerText heading="h3" text={chosen.answer.answer_text} />
              {chosen.answer.evaluation ? (
                <FreshFeedback fresh={submit.isSuccess && submit.variables.id === chosen.id}>
                  <Feedback evaluation={chosen.answer.evaluation} rubricVersion={interview.rubric_version} />
                </FreshFeedback>
              ) : (
                <div role="status" className="panel grid max-w-prose justify-items-start gap-4 p-6">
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
    <span className={score === undefined ? "text-xs leading-tight" : "font-semibold"}>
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
    <section ref={ref} tabIndex={-1} aria-label="Feedback" className="panel arrive scroll-mt-6 p-5 outline-none sm:p-8">
      <h3 className="sr-only">Feedback</h3>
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
  const words = text.trim() ? text.trim().split(/\s+/).length : 0;
  return (
    <form
      className="grid max-w-[50rem] gap-4"
      onSubmit={(event) => {
        event.preventDefault();
        if (!empty && !blocked) onSubmit(text);
      }}
    >
      <div className="flex items-baseline justify-between gap-4">
        <label htmlFor={id} className="font-semibold">
          Your answer
        </label>
        <Stopwatch questionId={question.id} />
      </div>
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
        onKeyDown={(event) => {
          if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) event.currentTarget.form?.requestSubmit();
        }}
        className={`${CONTROL} min-h-60 resize-y rounded-panel p-5 text-lg leading-relaxed read-only:opacity-70`}
      />
      <div className="flex flex-wrap justify-between gap-x-6 gap-y-1 text-sm text-soft">
        <p id={`${id}-hint`}>
          {left < 1000
            ? `${left.toLocaleString()} characters left.`
            : "Your draft is kept in this browser until you submit it."}
        </p>
        <p>{words === 1 ? "1 word" : `${words.toLocaleString()} words`}</p>
      </div>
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
              : "Or press Ctrl + Enter."}
        </p>
      </div>
    </form>
  );
}

/** Only voices on this device. The others would send the question to the browser's maker. */
const deviceVoice = () =>
  window.speechSynthesis?.getVoices().find((voice) => voice.localService && voice.lang.startsWith("en"));

function Listen({ text }: { text: string }) {
  const [voice, setVoice] = useState(deviceVoice);
  const [speaking, setSpeaking] = useState(false);
  useEffect(() => {
    if (!window.speechSynthesis) return;
    const find = () => setVoice(deviceVoice()); // Browsers load the voices after the page.
    speechSynthesis.addEventListener("voiceschanged", find);
    return () => {
      speechSynthesis.removeEventListener("voiceschanged", find);
      speechSynthesis.cancel();
    };
  }, []);
  if (!voice) return null;
  return (
    <Button
      look="secondary"
      className="mt-5 min-h-10 text-sm"
      onClick={() => {
        speechSynthesis.cancel();
        if (speaking) return setSpeaking(false);
        const speech = new SpeechSynthesisUtterance(text);
        speech.voice = voice;
        speech.onend = speech.onerror = () => setSpeaking(false);
        speechSynthesis.speak(speech);
        setSpeaking(true);
      }}
    >
      {speaking ? "Stop reading" : "Read the question aloud"}
    </Button>
  );
}

/** Seconds spent on each open question. There is no limit, and a reload starts again. */
const timeSpent = new Map<number, number>();

function Stopwatch({ questionId }: { questionId: number }) {
  const [seconds, setSeconds] = useState(() => timeSpent.get(questionId) ?? 0);
  useEffect(() => {
    const timer = setInterval(() => {
      if (document.hidden) return;
      const next = (timeSpent.get(questionId) ?? 0) + 1;
      timeSpent.set(questionId, next);
      setSeconds(next);
    }, 1000);
    return () => clearInterval(timer);
  }, [questionId]);
  return (
    <span role="timer" aria-label="Time on this question" className="text-sm text-soft tabular-nums">
      {Math.floor(seconds / 60)}:{String(seconds % 60).padStart(2, "0")}
    </span>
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
