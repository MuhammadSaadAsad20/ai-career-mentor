import { Link, useSearchParams } from "react-router";
import type { InterviewSummary } from "../api";
import { PageTitle } from "../components/Layout";
import { Facts } from "../components/Results";
import { ButtonLink, LoadError, Loading } from "../components/ui";
import { PAGE_SIZE, useInterviews } from "../queries";
import { formatScore } from "../rubric";

export function History() {
  const [search] = useSearchParams();
  const page = Math.max(1, Math.floor(Number(search.get("page"))) || 1);
  const { data, error, refetch } = useInterviews(page);
  const pages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1;
  return (
    <>
      <PageTitle title="Your interviews">
        <ButtonLink to="/interviews/new">New interview</ButtonLink>
      </PageTitle>
      {error && !data ? (
        <LoadError error={error} retry={refetch} />
      ) : !data ? (
        <Loading />
      ) : data.total === 0 ? (
        <div className="max-w-prose rounded-2xl bg-surface p-7 ring-1 ring-line">
          <h2 className="font-voice text-2xl">No interviews yet</h2>
          <p className="mt-3">
            Pick a role and answer five questions. If you want to know what to expect first, read the{" "}
            <Link to="/sample" className="link">
              sample interview
            </Link>
            .
          </p>
        </div>
      ) : (
        <>
          <ul className="border-t border-line">
            {data.items.map((interview) => (
              <Row key={interview.id} interview={interview} />
            ))}
          </ul>
          {data.items.length === 0 ? <p className="py-6">There is nothing on this page.</p> : null}
          {pages > 1 || page > 1 ? (
            <nav aria-label="Pages" className="mt-8 flex flex-wrap items-center gap-4">
              {page > 1 ? (
                <ButtonLink look="secondary" to={`?page=${Math.min(page - 1, pages)}`}>
                  Newer
                </ButtonLink>
              ) : null}
              <span>
                Page {page} of {pages}
              </span>
              {page < pages ? (
                <ButtonLink look="secondary" to={`?page=${page + 1}`}>
                  Older
                </ButtonLink>
              ) : null}
            </nav>
          ) : null}
        </>
      )}
    </>
  );
}

function Row({ interview }: { interview: InterviewSummary }) {
  return (
    <li className="relative flex items-center justify-between gap-5 border-b border-line py-4 hover:bg-track sm:px-3">
      <div className="min-w-0">
        <h2 className="text-lg leading-snug font-bold wrap-anywhere">
          {/* The whole row can be clicked, but only the name is read out as the link. */}
          <Link to={`/interviews/${interview.id}`} className="after:absolute after:inset-0 hover:underline">
            {interview.role}
          </Link>
        </h2>
        <p className="text-sm text-soft">
          <Facts interview={interview} />
        </p>
      </div>
      <Outcome interview={interview} />
    </li>
  );
}

function Outcome({ interview }: { interview: InterviewSummary }) {
  if (interview.status === "in_progress") {
    return <span className="shrink-0 rounded-md bg-mark px-2.5 py-1 text-sm font-semibold">In progress</span>;
  }
  const score = interview.overall_score ?? interview.legacy_score;
  if (interview.status === "cancelled" || score === null) {
    return <span className="shrink-0 text-sm text-soft">No score</span>;
  }
  return (
    <span className="shrink-0 text-right">
      <span className="block text-2xl leading-none font-bold">
        {formatScore(score)}
        <span className="sr-only"> out of 10</span>
      </span>
      {interview.overall_score === null ? <span className="text-xs text-soft">Older scoring</span> : null}
    </span>
  );
}
