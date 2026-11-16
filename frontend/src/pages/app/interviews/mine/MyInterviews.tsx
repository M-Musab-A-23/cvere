import { Link } from "react-router-dom";
import { api } from "../../../../api.js";
import { PageError } from "../../../../components/app/PageError";
import { PageHeader } from "../../../../components/app/PageHeader";
import { Badge } from "../../../../components/ui/Badge";
import { EmptyState } from "../../../../components/ui/EmptyState";
import { Skeleton } from "../../../../components/ui/Skeleton";
import { formatClock } from "../../../../utils/time.js";
import useLoad from "../../../../utils/useLoad.js";
import { Card } from "../../candidate/Card";
import { Availability } from "../availability/Availability";
import { groupByDay, scorecardBadge, split, type MyInterview, type MyInterviewsData } from "./interviewDays";

function Row({ row, zone }: { row: MyInterview; zone: string }) {
  const badge = scorecardBadge(row.scorecard_status);
  return (
    <li className="flex flex-wrap items-center justify-between gap-ds-sm border-b border-line-subtle py-ds-xs last:border-b-0">
      <div className="flex min-w-0 flex-col gap-1">
        <Link to={`/app/interviews/${row.id}`} className="focus-ring w-fit rounded-sm text-label-m text-ink underline-offset-2 hover:underline">
          <span className="font-mono">{row.label}</span> · {row.stage}
        </Link>
        <span className="text-label-s text-ink-muted">
          <span className="tabular-nums">
            {formatClock(row.starts_at, zone)}–{formatClock(row.ends_at, zone)}
          </span>{" "}
          · {row.job_title}
        </span>
      </div>
      <div className="flex flex-wrap items-center gap-ds-xs">
        <Badge tone={row.kit_ready ? "success" : "neutral"}>{row.kit_ready ? "Kit ready" : "Kit not ready"}</Badge>
        <Badge tone={badge.tone}>{badge.label}</Badge>
        <a href={api.bookingIcsUrl(row.id)} download className="focus-ring rounded-sm text-label-m text-accent underline">
          Calendar file
        </a>
      </div>
    </li>
  );
}

function Days({ title, rows, zone, empty }: { title: string; rows: MyInterview[]; zone: string; empty: string }) {
  const days = groupByDay(rows, zone);
  return (
    <Card title={title} aside={<Badge noDot>{rows.length}</Badge>}>
      {days.length === 0 ? (
        <p className="m-0 text-body-s text-ink-muted">{empty}</p>
      ) : (
        days.map((d) => (
          <section key={d.day} aria-label={d.day} className="flex flex-col">
            <h3 className="font-mono text-overline uppercase text-ink-muted">{d.day}</h3>
            <ul className="m-0 list-none p-0">
              {d.rows.map((r) => (
                <Row key={r.id} row={r} zone={zone} />
              ))}
            </ul>
          </section>
        ))
      )}
    </Card>
  );
}

/** /app/interviews: the person's interviews by day, upcoming and past, with where their scorecard
 *  stands, and their availability. Candidates appear by code only. */
export default function MyInterviews() {
  const { data, error, loading, retry } = useLoad<MyInterviewsData>(() => api.myInterviews() as Promise<MyInterviewsData>, []);
  const header = (
    <PageHeader
      overline="Interviews"
      title="My interviews"
      description={data ? `Times in ${data.time_zone}. Candidates appear by code only.` : "Candidates appear by code only."}
    />
  );
  if (loading && !data) {
    return (
      <div className="flex min-w-0 flex-col gap-ds-md">
        {header}
        <div role="status" aria-label="Loading interviews" className="flex flex-col gap-ds-md">
          <Skeleton className="h-40 w-full" />
          <Skeleton className="h-40 w-full" />
        </div>
      </div>
    );
  }
  if (!data) {
    return (
      <div className="flex min-w-0 flex-col gap-ds-md">
        {header}
        <PageError title="Your interviews could not be loaded" message={error?.message} onRetry={retry} />
      </div>
    );
  }
  const { upcoming, past } = split(data);
  return (
    <div className="flex min-w-0 flex-col gap-ds-md">
      {header}
      {upcoming.length === 0 && past.length === 0 ? (
        <EmptyState title="No interviews yet" icon="calendar">
          Publish your availability below; candidates book a time themselves.
        </EmptyState>
      ) : (
        <>
          <Days title="Upcoming" rows={upcoming} zone={data.time_zone} empty="No upcoming interviews." />
          <Days title="Past" rows={past} zone={data.time_zone} empty="No past interviews." />
        </>
      )}
      <Availability />
    </div>
  );
}
