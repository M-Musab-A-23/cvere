import { useMemo, useState } from "react";
import { Container } from "../../components/Container";
import { Button, Callout, EmptyState, JobCard, Search, Segmented, Skeleton } from "../../components/ui";
import { api } from "../../api.js";
import { careersStats } from "../../mocks/data";
import { USE_MOCKS } from "../../mocks/flag";
import type { PublicJobCard } from "../../types/api";
import { closesLabel, employmentLabel } from "../../utils/jobs";
import useLoad from "../../utils/useLoad.js";

function Stat({ value, label }: { value: string; label: string }) {
  return (
    <div className="glass-panel flex min-w-[103px] flex-col gap-1 !rounded-card px-[21px] py-[19px]">
      <span className="font-heading text-h3 text-ink">{value}</span>
      <span className="text-label-s text-ink-muted">{label}</span>
    </div>
  );
}

function matches(job: PublicJobCard, text: string) {
  const q = text.trim().toLowerCase();
  if (!q) return true;
  return [job.title, job.summary, job.department, job.location].some((f) => f?.toLowerCase().includes(q));
}

export default function CareersList() {
  const { data: jobs, error, loading, reload } = useLoad<PublicJobCard[]>(() => api.publicJobs(), []);
  const [query, setQuery] = useState("");
  const [department, setDepartment] = useState("all");

  const departments = useMemo(
    () => Array.from(new Set((jobs ?? []).map((j) => j.department).filter((d): d is string => Boolean(d)))).sort(),
    [jobs]
  );
  const shown = useMemo(
    () => (jobs ?? []).filter((j) => (department === "all" || j.department === department) && matches(j, query)),
    [jobs, department, query]
  );

  return (
    <Container className="flex flex-col gap-8 pb-8 pt-12">
      <header className="flex flex-wrap items-end justify-between gap-6">
        <div className="flex max-w-[600px] flex-col gap-4">
          <p className="text-overline text-accent">Careers</p>
          <h1 className="text-h1 text-ink sm:text-display-l">Open roles</h1>
          <p className="text-body-m text-ink-muted lg:text-body-l">
            Every role lists what you will be assessed on, so you know what matters before you apply.
          </p>
        </div>
        {jobs && (
          <div className="flex gap-3">
            <Stat value={String(jobs.length)} label={jobs.length === 1 ? "open role" : "open roles"} />
            {USE_MOCKS && <Stat value={`${careersStats.averageDecisionDays} days`} label="average decision time" />}
          </div>
        )}
      </header>

      {jobs && jobs.length > 0 && (
        <div className="glass-panel flex flex-wrap items-center justify-between gap-4 !rounded-[32px] p-2 md:!rounded-full">
          <Search
            aria-label="Search open roles"
            placeholder="Search roles…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            className="w-full md:w-[420px]"
          />
          {departments.length > 1 && (
            <Segmented
              aria-label="Filter by team"
              value={department}
              onChange={setDepartment}
              options={[{ value: "all", label: "All roles" }, ...departments.map((d) => ({ value: d, label: d }))]}
              className="max-w-full overflow-x-auto"
            />
          )}
        </div>
      )}

      {error && !jobs && (
        <Callout tone="danger" title="We could not load the open roles" role="alert">
          <p>{error.message}</p>
          <Button variant="secondary" size="M" onClick={reload} className="mt-3">
            Try again
          </Button>
        </Callout>
      )}

      {loading && !jobs && (
        <div role="status" aria-label="Loading open roles" className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} className="h-[230px] !rounded-card" />
          ))}
        </div>
      )}

      {jobs && jobs.length === 0 && (
        <EmptyState title="No open positions right now" icon="briefcase">
          Please check back soon.
        </EmptyState>
      )}

      {jobs && jobs.length > 0 && shown.length === 0 && (
        <EmptyState
          title="No roles match your search"
          icon="search"
          action={
            <Button
              variant="secondary"
              onClick={() => {
                setQuery("");
                setDepartment("all");
              }}
            >
              Clear search
            </Button>
          }
        >
          Try a different word, or show all roles.
        </EmptyState>
      )}

      {shown.length > 0 && (
        <ul className="m-0 grid list-none gap-6 p-0 md:grid-cols-2 lg:grid-cols-3">
          {shown.map((job) => (
            <li key={job.id} className="flex">
              <JobCard
                className="w-full"
                to={`/careers/${job.id}`}
                title={job.title}
                summary={`${job.summary}${job.summary.length >= 200 ? "…" : ""}`}
                closing={closesLabel(job.closes_at) ?? undefined}
                team={job.department ?? undefined}
                workType={employmentLabel(job.employment_type)}
              />
            </li>
          ))}
        </ul>
      )}

      <Callout tone="fairness" title="How we assess applications" className="max-w-[760px]">
        An automated system helps us read CVs and checks only the links you give us. Names never reach the model, a
        person makes every decision, and you can ask for a human review.
      </Callout>
    </Container>
  );
}
