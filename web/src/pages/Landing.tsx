import { type CSSProperties, type ReactNode, useEffect, useRef, useState } from "react";
import { RingColour } from "../components/Feedback";
import { useDocumentTitle } from "../components/Layout";
import { ScoreBlock } from "../components/ScoreBlock";
import { ButtonLink } from "../components/ui";
import { useAccount } from "../queries";
import { Room } from "../room/Room";
import stillSeat from "../room/still-seat.webp";
import { CATEGORIES, CURRENT_WEIGHTS, formatScore, scoreAnswer } from "../rubric";
import { DEMO, SAMPLE } from "../sample";

export function Landing() {
  useDocumentTitle("AI Career Mentor");
  return (
    <div data-theme="dark" className="bg-page text-ink">
      <Story />
      <Rubric />
      <Facts />
      <Seat />
    </div>
  );
}

function Start() {
  const { data: account } = useAccount();
  return account ? (
    <ButtonLink to="/interviews/new">Start an interview</ButtonLink>
  ) : (
    <ButtonLink to="/signup">Create an account</ButtonLink>
  );
}

/** The room stays in place while the text scrolls over it, and each part changes its lights. */
function Story() {
  const [step, setStep] = useState(0);
  const [chosen, setChosen] = useState(0);
  const demo = scoreAnswer(DEMO.answers[chosen]!.scores);
  const scenes: { scores?: (number | null)[]; waiting?: number }[] = [
    {},
    { scores: [null, null, null, null, null], waiting: 0 },
    { scores: [demo, null, null, null, null] },
    { scores: SAMPLE.question_scores },
  ];
  return (
    <section>
      <div className="sticky top-0 h-svh overflow-hidden">
        {/* On a small screen the room moves up, so that the text below does not cover the rings. */}
        <div
          className={`absolute inset-0 transition-transform duration-800 ease-land ${step ? "max-lg:-translate-y-[17svh]" : ""}`}
        >
          <Room {...scenes[step]} />
          <div className="shade-side absolute inset-0 max-lg:hidden" />
          <div className="shade-ends absolute inset-0 lg:hidden" />
        </div>
      </div>
      <div className="wrap relative -mt-[100svh]">
        <Step onEnter={() => setStep(0)} className="justify-between pt-24 pb-8">
          <h1 className="wide arrive max-w-[11ch] text-[clamp(2.7rem,6.1vw,5.6rem)] leading-[0.98]">
            Sit the interview before the interview.
          </h1>
          <div className="arrive" style={{ "--step": 3 } as CSSProperties}>
            <p className="max-w-[29rem] text-lg lg:mt-7">
              Five technical questions for the role you want. Answer in writing, see how each answer scored, and compare
              it with a stronger one.
            </p>
            <div className="mt-7 flex flex-wrap gap-3">
              <Start />
              <ButtonLink to="/sample" look="secondary">
                See a sample interview
              </ButtonLink>
            </div>
          </div>
        </Step>

        <Step onEnter={() => setStep(1)}>
          <h2 className={TITLE}>The room starts dark.</h2>
          <p className={TEXT}>
            Say which role you are after, how long you have worked and how hard it should be. Then five questions are
            written for you. Each has its own ring of light, and none is on yet.
          </p>
        </Step>

        <Step onEnter={() => setStep(2)}>
          <h2 className={TITLE}>A better answer burns brighter.</h2>
          <Demo chosen={chosen} onChoose={setChosen} />
        </Step>

        <Step onEnter={() => setStep(3)}>
          <h2 className={TITLE}>Five questions later, you can see where you stand.</h2>
          <ol className="mt-5 grid max-w-[31rem] grid-cols-5 gap-1.5 lg:mt-7 lg:grid-cols-1 lg:gap-px lg:overflow-hidden lg:rounded-panel">
            {SAMPLE.questions.map((question) => {
              const score = question.answer?.evaluation?.score;
              return (
                <li key={question.id} className="grid min-h-18 content-center items-center justify-items-center gap-2 rounded-xl bg-surface/95 px-1 py-2 lg:min-h-0 lg:grid-cols-[auto_1fr_auto] lg:justify-items-start lg:gap-3.5 lg:rounded-none lg:px-4 lg:py-3">
                  <RingColour number={question.question_number} />
                  <span className="text-sm leading-snug max-lg:sr-only">{question.question_text}</span>
                  <span className={score === undefined ? "text-xs text-soft lg:text-sm" : "text-lg font-semibold"}>
                    {score === undefined ? "Skipped" : formatScore(score)}
                  </span>
                </li>
              );
            })}
          </ol>
          <p className="mt-5 text-soft">
            This is our sample interview, written by hand. It scored {formatScore(SAMPLE.overall_score!)} out of 10.
          </p>
        </Step>
      </div>
    </section>
  );
}

const TITLE = "wide max-w-[15ch] text-[clamp(2rem,4.2vw,3.6rem)]";
const TEXT = "mt-4 max-w-[29rem] text-lg lg:mt-6";

function Step({ onEnter, className = "justify-end pt-[45svh] pb-6", children }: { onEnter: () => void; className?: string; children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null);
  const enter = useRef(onEnter);
  enter.current = onEnter;
  useEffect(() => {
    // Fires when the step crosses the middle of the screen.
    const observer = new IntersectionObserver(([entry]) => entry?.isIntersecting && enter.current(), {
      rootMargin: "-50% 0px",
    });
    observer.observe(ref.current!);
    return () => observer.disconnect();
  }, []);
  return (
    <div ref={ref} className={`flex min-h-svh flex-col lg:justify-center lg:py-24 ${className}`}>
      {children}
    </div>
  );
}

function Demo({ chosen, onChoose }: { chosen: number; onChoose: (index: number) => void }) {
  const answer = DEMO.answers[chosen]!;
  return (
    <figure className="mt-5 w-full max-w-[33rem] rounded-panel bg-surface/95 p-4 sm:p-7 lg:mt-7">
      <p className="leading-snug font-semibold lg:text-lg">{DEMO.question}</p>
      <fieldset className="mt-4 grid lg:mt-5 grid-cols-2 rounded-full bg-track p-1">
        <legend className="sr-only">Example answer</legend>
        {DEMO.answers.map(({ name }, index) => (
          <label
            key={name}
            className="flex min-h-11 cursor-pointer items-center justify-center rounded-full px-1 text-center font-semibold transition-colors duration-200 max-sm:text-sm has-checked:bg-action has-checked:text-on-action has-focus-visible:outline-3 has-focus-visible:outline-offset-2 has-focus-visible:outline-focus"
          >
            <input
              type="radio"
              name="demo"
              className="sr-only"
              checked={index === chosen}
              onChange={() => onChoose(index)}
            />
            {name}
          </label>
        ))}
      </fieldset>
      {/* Both take the same place, so the longer one sets the height and nothing jumps. */}
      <div className="mt-3 mb-3 grid text-soft max-lg:text-sm lg:mt-4 lg:mb-5 *:[grid-area:1/1]">
        {DEMO.answers.map(({ name, text }, index) => (
          <p key={name} className={index === chosen ? undefined : "invisible"}>
            {text}
          </p>
        ))}
      </div>
      <p className="lg:hidden">
        <span className="wide text-3xl">{formatScore(scoreAnswer(answer.scores))}</span>{" "}
        <span className="ml-1 text-sm text-soft">out of 10</span>
      </p>
      <div className="max-lg:hidden">
        <ScoreBlock scores={answer.scores} rubricVersion={1} overall={scoreAnswer(answer.scores)} />
      </div>
      <figcaption className="mt-1 lg:mt-3 text-sm text-soft">An example written by hand, not by the AI.</figcaption>
    </figure>
  );
}

function Rubric() {
  return (
    <section className="relative bg-page py-24 sm:py-32">
      <div className="wrap">
        <div className="grid gap-x-16 gap-y-5 lg:grid-cols-2">
          <h2 className="wide max-w-[12ch] text-[clamp(2.1rem,4.2vw,3.6rem)]">A score you can check.</h2>
          <p className="max-w-prose self-end text-lg text-soft">
            The AI scores each category from 0 to 10. It never picks the overall score. Our code works that out from
            these fixed weights, so the same category scores always give the same result.
          </p>
        </div>
        {/* Each category is as wide, or on a phone as tall, as its weight. */}
        <ul
          className="mt-14 grid gap-1 lg:grid-cols-(--weights)"
          style={{ "--weights": CATEGORIES.map(({ key }) => `${CURRENT_WEIGHTS[key]}fr`).join(" ") } as CSSProperties}
        >
          {CATEGORIES.map(({ key, name, asks }) => (
            <li
              key={key}
              className="flex min-w-0 flex-col justify-between gap-6 bg-surface p-5 first:rounded-t-panel last:rounded-b-panel max-lg:min-h-(--tall) lg:min-h-80 lg:p-6 lg:first:rounded-l-panel lg:first:rounded-tr-none lg:last:rounded-r-panel lg:last:rounded-bl-none"
              style={{ "--tall": `${CURRENT_WEIGHTS[key] * 0.55}rem` } as CSSProperties}
            >
              <p className="wide text-5xl lg:text-6xl">{CURRENT_WEIGHTS[key]}%</p>
              <div>
                <h3 className="font-semibold">{name}</h3>
                <p className="mt-1 text-soft">{asks}</p>
              </div>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

function Facts() {
  return (
    <section className="relative bg-page pb-24 sm:pb-32">
      <div className="wrap grid gap-x-16 gap-y-10 lg:grid-cols-[1fr_2fr]">
        <h2 className="wide text-3xl">Before you sit down</h2>
        <dl className="grid gap-x-14 gap-y-9 sm:grid-cols-2">
          {[
            ["Technical questions only", "You choose the role and the difficulty. There are no behavioural or coding rounds."],
            ["Answers are final", "Like in a real interview, you cannot edit an answer after submitting it. You can stop and come back later."],
            ["Three new interviews a day", "Each one costs us money to run. If the monthly budget runs out, new interviews pause until next month."],
            ["Your answers go to OpenAI", "That is how they are scored. Other candidates never see them, and you can delete them at any time."],
          ].map(([term, text]) => (
            <div key={term} className="max-w-prose">
              <dt className="text-lg font-semibold">{term}</dt>
              <dd className="mt-1.5 text-soft">{text}</dd>
            </div>
          ))}
        </dl>
      </div>
    </section>
  );
}

function Seat() {
  return (
    <section className="relative bg-page">
      <div className="relative isolate h-[min(52rem,100svh)] overflow-hidden">
        <img src={stillSeat} alt="" loading="lazy" className="absolute inset-0 -z-10 size-full object-cover object-[50%_72%]" />
        <div className="absolute inset-0 -z-10 bg-linear-to-t from-page via-transparent to-page/70" />
        <div className="wrap flex h-full flex-col items-start justify-end gap-7 pb-16">
          <h2 className="wide max-w-[10ch] text-[clamp(2.7rem,6.1vw,5.6rem)] leading-[0.98]">This chair is yours.</h2>
          <Start />
        </div>
      </div>
    </section>
  );
}
