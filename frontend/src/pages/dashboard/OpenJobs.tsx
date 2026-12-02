import { Link } from "react-router-dom";
import { cn } from "../../utils/cn";
import { Badge } from "../../components/ui/Badge";
import { ButtonLink } from "../../components/ui/Button";
import { EmptyState } from "../../components/ui/EmptyState";
import type { DashboardJob } from "../../types/api";
import { formatDate } from "../../utils/format.js";
import { stageLabel } from "../../utils/stages";
import { closingText } from "./helpers";

const STAGES = ["applied", "screened", "shortlisted", "rejected"] as const;

function JobTile({ job }: { job: DashboardJob }) {
  const soon = job.days_until_closing != null && job.days_until_closing <= 3;
  return (
    <article aria-label={job.title} className="glass-card flex flex-col gap-ds-sm p-5">
      <h3 className="text-h4 text-ink">
        <Link to={`/app/jobs/${job.id}/board`} className="focus-ring rounded-sm no-underline">
          {job.title}
        </Link>
      </h3>
      <p className={cn("text-label-s", soon ? "text-status-danger" : "text-ink-muted")}>
        {closingText(job.days_until_closing)}
        {job.closes_at && ` (${formatDate(job.closes_at)})`}
      </p>
      {/* Four counts in a row when the tile is wide enough, two by two when it is not: a column is
          never narrower than its longest label ("Shortlisted"), so the labels cannot overlap. */}
      <dl data-testid={`counts-${job.id}`} className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,6rem),1fr))] gap-x-ds-sm gap-y-2 text-center">
        {STAGES.map((key) => (
          <div key={key} className="min-w-0">
            <dt className="break-words text-label-s text-ink-muted">{stageLabel(key)}</dt>
            <dd data-testid={`count-${job.id}-${key}`} className="text-h4 text-ink">
              {job.counts[key]}
            </dd>
          </div>
        ))}
      </dl>
      {job.suggested_undecided > 0 ? (
        <p className="flex flex-wrap items-center gap-2 text-label-m">
          <Badge tone="info">Suggested</Badge>
          <Link to={`/app/jobs/${job.id}/board`} className="focus-ring rounded-sm text-accent">
            {job.suggested_undecided} {job.suggested_undecided === 1 ? "candidate" : "candidates"} to decide
          </Link>
        </p>
      ) : (
        <p className="text-label-s text-ink-muted">No suggested candidates waiting.</p>
      )}
      <div className="mt-auto flex flex-wrap gap-ds-xs">
        <ButtonLink to={`/app/jobs/${job.id}/board`}>Board</ButtonLink>
        <ButtonLink to={`/app/jobs/${job.id}?tab=ranking`} variant="secondary">
          Ranking
        </ButtonLink>
      </div>
    </article>
  );
}

/** One card per open job: closing date, candidates per stage and what is waiting for a decision. */
export function OpenJobs({ jobs }: { jobs: DashboardJob[] }) {
  return (
    <section aria-labelledby="open-jobs-heading" className="flex flex-col gap-ds-sm">
      <h2 id="open-jobs-heading" className="text-h4 text-ink">
        Open jobs
      </h2>
      {jobs.length === 0 ? (
        <EmptyState
          title="No open jobs"
          action={
            <ButtonLink to="/app/jobs/new" icon="plus">
              New job
            </ButtonLink>
          }
        >
          Publish a job to see it here.
        </EmptyState>
      ) : (
        <div className="grid grid-cols-1 gap-ds-md md:grid-cols-2 2xl:grid-cols-3">
          {jobs.map((job) => (
            <JobTile key={job.id} job={job} />
          ))}
        </div>
      )}
    </section>
  );
}
