import { useState } from "react";
import { useDocumentTitle } from "../components/Layout";
import { ScoreBlock } from "../components/ScoreBlock";
import { ButtonLink } from "../components/ui";
import { useAccount } from "../queries";
import { CATEGORIES, CURRENT_WEIGHTS, scoreAnswer } from "../rubric";
import { DEMO } from "../sample";

export function Landing() {
  useDocumentTitle("AI Career Mentor");
  const { data: account } = useAccount();
  return (
    <>
      <section className="grid items-center gap-x-14 gap-y-12 pt-12 pb-20 lg:grid-cols-[5fr_6fr] lg:pt-20">
        <div>
          <h1 className="font-voice text-[clamp(2.35rem,5.4vw,3.6rem)] leading-[1.08] tracking-[-0.01em]">
            Answer the question. See <span className="marked">exactly</span> how it scored.
          </h1>
          <p className="mt-6 max-w-[34rem] text-lg">
            AI Career Mentor asks five technical questions for your role. Type your answers, and after each one you get
            scores in five categories, what to improve, and a stronger answer to compare with.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            {account ? (
              <ButtonLink to="/interviews/new">Start an interview</ButtonLink>
            ) : (
              <ButtonLink to="/signup">Create an account</ButtonLink>
            )}
            <ButtonLink to="/sample" look="secondary">
              See a sample interview
            </ButtonLink>
          </div>
        </div>
        <Demo />
      </section>

      <section className="grid gap-x-14 gap-y-8 border-t border-line pt-14 pb-16 lg:grid-cols-[5fr_6fr]">
        <div className="max-w-prose">
          <h2 className="font-voice text-2xl leading-tight sm:text-3xl">A score you can check</h2>
          <p className="mt-4">
            The AI scores each category from 0 to 10. It never picks the overall score. Our code works that out from
            fixed weights, so the same category scores always give the same result.
          </p>
          <p className="mt-3">
            In the chart, a heavier category gets a thicker bar. The filled part of the block is your overall score.
          </p>
        </div>
        <table className="w-full self-start text-left">
          <thead className="border-b border-control text-sm">
            <tr>
              <th className="py-2 pr-4 font-semibold">Category</th>
              <th className="py-2 pr-4 font-semibold max-sm:hidden">What it asks</th>
              <th className="py-2 text-right font-semibold">Weight</th>
            </tr>
          </thead>
          <tbody>
            {CATEGORIES.map(({ key, name, asks }) => (
              <tr key={key} className="align-top">
                <th scope="row" className="py-2 pr-4 font-semibold">
                  {name}
                  <span className="block font-normal text-soft sm:hidden">{asks}</span>
                </th>
                <td className="py-2 pr-4 max-sm:hidden">{asks}</td>
                <td className="py-2 text-right">{CURRENT_WEIGHTS[key]}%</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section className="border-t border-line pt-14">
        <h2 className="font-voice text-2xl leading-tight sm:text-3xl">Before you start</h2>
        <dl className="mt-6 grid gap-x-14 gap-y-7 sm:grid-cols-2">
          {[
            ["Technical questions only", "You choose the role and the difficulty. There are no behavioural or coding rounds."],
            ["Answers are final", "Like in a real interview, you cannot edit an answer after submitting it. You can stop and come back later."],
            ["Three new interviews a day", "Each one costs us money to run. If the monthly budget runs out, new interviews pause until next month."],
            ["Your answers go to OpenAI", "That is how they are scored. Other candidates never see them, and you can delete them at any time."],
          ].map(([term, text]) => (
            <div key={term} className="max-w-prose">
              <dt className="font-bold">{term}</dt>
              <dd className="mt-1">{text}</dd>
            </div>
          ))}
        </dl>
      </section>
    </>
  );
}

function Demo() {
  const [chosen, setChosen] = useState(0);
  const answer = DEMO.answers[chosen]!;
  return (
    <figure className="rounded-2xl bg-surface p-5 ring-1 ring-line sm:p-7">
      <p className="font-voice text-xl leading-snug">{DEMO.question}</p>
      <fieldset className="mt-5 grid grid-cols-2 rounded-lg bg-track p-1">
        <legend className="sr-only">Example answer</legend>
        {DEMO.answers.map(({ name }, index) => (
          <label
            key={name}
            className="flex min-h-10 cursor-pointer items-center justify-center rounded-md px-1 text-center font-semibold max-sm:text-sm has-checked:bg-surface has-checked:ring-1 has-checked:ring-control has-focus-visible:outline-3 has-focus-visible:outline-plum"
          >
            <input
              type="radio"
              name="demo"
              className="sr-only"
              checked={index === chosen}
              onChange={() => setChosen(index)}
            />
            {name}
          </label>
        ))}
      </fieldset>
      {/* Both take the same place, so the longer one sets the height and nothing jumps. */}
      <div className="mt-4 mb-5 grid *:[grid-area:1/1]">
        {DEMO.answers.map(({ name, text }, index) => (
          <p key={name} className={index === chosen ? undefined : "invisible"}>
            {text}
          </p>
        ))}
      </div>
      <ScoreBlock scores={answer.scores} rubricVersion={1} overall={scoreAnswer(answer.scores)} />
      <figcaption className="mt-4 text-sm text-soft">An example written by hand, not by the AI.</figcaption>
    </figure>
  );
}
