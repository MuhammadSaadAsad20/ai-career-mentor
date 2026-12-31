import { CATEGORIES, type CategoryScores, formatScore, weightsFor } from "../rubric";

/**
 * The score as an area. Each bar is as thick as its category's weight and as long as its score,
 * so the filled share of the whole block is exactly the overall score.
 */
export function ScoreBlock({
  scores,
  rubricVersion,
  overall,
}: {
  scores: CategoryScores;
  rubricVersion: number | null;
  overall?: number;
}) {
  const weights = weightsFor(rubricVersion);
  const shown = CATEGORIES.filter(({ key }) => scores[key] !== null);
  return (
    // In a narrow place the long labels wrap, which leaves room for the bars.
    <div className="@container">
      <div className="grid grid-cols-[7.75rem_1fr_2.1rem] text-sm @md:grid-cols-[auto_1fr_2.75rem]">
        <ul className="contents">
          {shown.map(({ key, name }) => {
            const score = scores[key] ?? 0;
            // 1.9 pixels per percent makes the thinnest bar, 15%, just tall enough for its label.
            const height = Math.round((weights?.[key] ?? 15) * 1.9);
            return (
              <li key={key} className="col-span-3 grid grid-cols-subgrid items-center" style={{ height }}>
                <span className="pr-3 leading-tight">
                  {name}
                  {weights ? <span className="text-soft"> {weights[key]}%</span> : null}
                </span>
                <span aria-hidden className="relative h-full overflow-hidden rounded-r-md border-b-2 border-surface bg-track">
                  <span className="bar absolute inset-0 block rounded-r-md bg-bar" style={{ transform: `scaleX(${score / 10})` }} />
                </span>
                <span className="pl-2 text-right font-semibold">
                  {formatScore(Math.round(score * 10) / 10)}
                  <span className="sr-only"> out of 10</span>
                </span>
              </li>
            );
          })}
        </ul>
        {overall === undefined ? null : (
          <div aria-hidden className="col-start-2 relative h-7">
            <span
              className="absolute top-0 flex -translate-x-1/2 flex-col items-center font-semibold"
              style={{ left: `${overall * 10}%` }}
            >
              <span className="h-1.5 w-0.5 bg-ink" />
              {formatScore(overall)}
            </span>
          </div>
        )}
      </div>
    </div>
  );
}
