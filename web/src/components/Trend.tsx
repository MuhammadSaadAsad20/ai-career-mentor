import { useState } from "react";
import { Link } from "react-router";
import type { ScoredInterview } from "../api";
import { CATEGORIES, type Category, formatScore } from "../rubric";

type Measure = "overall_score" | Category;
const MEASURES: { key: Measure; name: string }[] = [{ key: "overall_score", name: "Overall" }, ...CATEGORIES];
const dayFormat = new Intl.DateTimeFormat(undefined, { day: "numeric", month: "short" });
const round = (score: number) => formatScore(Math.round(score * 10) / 10);

/** One score per interview, from the oldest to the newest. Every point opens its interview. */
export function Trend({ scored }: { scored: ScoredInterview[] }) {
  const [measure, setMeasure] = useState<Measure>("overall_score");
  const points = scored.map((interview, index) => ({
    interview,
    score: interview[measure],
    left: scored.length === 1 ? 50 : (index / (scored.length - 1)) * 100,
  }));
  const last = points.at(-1)!;
  return (
    <section className="panel @container p-5 sm:p-8">
      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-3">
        <h2 className="wide text-2xl">Your scores over time</h2>
        <label className="flex items-center gap-2.5 text-sm">
          <span className="text-soft">Show</span>
          <select
            value={measure}
            onChange={(event) => setMeasure(event.target.value as Measure)}
            className="min-h-11 rounded-full bg-raised px-4 font-semibold text-ink ring-1 ring-line ring-inset"
          >
            {MEASURES.map(({ key, name }) => (
              <option key={key} value={key}>
                {name}
              </option>
            ))}
          </select>
        </label>
      </div>
      <div className="mt-7 grid grid-cols-[1.75rem_1fr] text-xs text-soft">
        <div aria-hidden className="relative h-56">
          {[10, 5, 0].map((value) => (
            <span key={value} className="absolute left-0 -translate-y-1/2" style={{ top: `${100 - value * 10}%` }}>
              {value}
            </span>
          ))}
        </div>
        <div className="relative mr-5 ml-2 h-56">
          {[0, 50, 100].map((top) => (
            <span key={top} className="absolute -inset-x-2 h-px bg-line" style={{ top: `${top}%` }} />
          ))}
          <svg
            key={measure}
            aria-hidden
            viewBox="0 0 100 100"
            preserveAspectRatio="none"
            className="sweep absolute inset-0 size-full overflow-visible"
          >
            <polyline
              points={points.map(({ left, score }) => `${left},${100 - score * 10}`).join(" ")}
              fill="none"
              vectorEffect="non-scaling-stroke"
              className="stroke-bar stroke-[2.5]"
              strokeLinejoin="round"
            />
          </svg>
          <ol>
            {points.map(({ interview, left, score }) => (
              <li key={interview.id}>
                <Link
                  to={`/interviews/${interview.id}`}
                  aria-label={`${interview.role}, ${dayFormat.format(new Date(interview.created_at))}: ${round(score)} out of 10`}
                  className="group absolute grid size-8 -translate-1/2 place-items-center rounded-full transition-[top] duration-800 ease-land hover:z-10 focus-visible:z-10"
                  style={{ left: `${left}%`, top: `${100 - score * 10}%` }}
                >
                  <span className="size-2.5 rounded-full bg-bar ring-2 ring-surface transition-transform duration-200 group-hover:scale-150" />
                  <span
                    aria-hidden
                    className={`pointer-events-none absolute bottom-full w-max max-w-48 rounded-xl bg-ink px-3 py-2 text-page opacity-0 transition-opacity duration-200 group-hover:opacity-100 group-focus-visible:opacity-100 ${left < 25 ? "left-0" : left > 75 ? "right-0" : ""}`}
                  >
                    <strong className="block text-base">{round(score)}</strong>
                    <span className="block truncate">{interview.role}</span>
                    {dayFormat.format(new Date(interview.created_at))}
                  </span>
                </Link>
              </li>
            ))}
          </ol>
        </div>
        <p className="col-start-2 mt-3 mr-5 ml-2 flex justify-between gap-4">
          <span>{scored.length > 1 ? dayFormat.format(new Date(scored[0]!.created_at)) : ""}</span>
          <span>{dayFormat.format(new Date(last.interview.created_at))}</span>
        </p>
      </div>
      {scored.length === 1 ? (
        <p className="mt-3 text-soft">Your next interview adds a second point, and then you can see a trend.</p>
      ) : (
        <details className="mt-3">
          <summary className="link inline-flex min-h-11 items-center text-sm">Show as a table</summary>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-control">
                  <th className="py-2 pr-4 font-semibold">Interview</th>
                  {MEASURES.map(({ key, name }) => (
                    <th key={key} className="py-2 pr-4 text-right font-semibold">
                      {name}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="tabular-nums">
                {scored.toReversed().map((interview) => (
                  <tr key={interview.id}>
                    <th scope="row" className="min-w-40 py-2 pr-4 font-normal wrap-anywhere">
                      {interview.role}, {dayFormat.format(new Date(interview.created_at))}
                    </th>
                    {MEASURES.map(({ key }) => (
                      <td key={key} className="py-2 pr-4 text-right">
                        {round(interview[key])}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      )}
    </section>
  );
}
