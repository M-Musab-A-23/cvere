import { useMemo, useState } from "react";
import { api } from "../../../api.js";
import { STAFF, useAuth } from "../../../auth/AuthContext.jsx";
import { PageError } from "../../../components/app/PageError";
import { PageHeader } from "../../../components/app/PageHeader";
import { ButtonLink } from "../../../components/ui/Button";
import { EmptyState } from "../../../components/ui/EmptyState";
import { Search } from "../../../components/ui/Search";
import { Segmented } from "../../../components/ui/Segmented";
import { Skeleton } from "../../../components/ui/Skeleton";
import useLoad from "../../../utils/useLoad.js";
import { JobsTable } from "./JobsTable";
import { STATUS_FILTERS, countByStatus, filterJobs, type StatusFilter } from "./jobsFilter";
import type { Job } from "./types";

function JobsSkeleton() {
  return (
    <div role="status" aria-label="Loading jobs" className="glass-card flex flex-col gap-ds-sm p-ds-lg">
      {Array.from({ length: 5 }, (_, i) => (
        <Skeleton key={i} className="h-10 w-full" />
      ))}
    </div>
  );
}

/** /app/jobs: every job for staff, and the assigned jobs for an interviewer. */
export default function JobsList() {
  const { user } = useAuth();
  const staff = STAFF.includes(user?.role ?? "");
  const { data: jobs, error, loading, retry } = useLoad<Job[]>(() => api.jobs() as Promise<Job[]>, []);
  const [status, setStatus] = useState<StatusFilter>("all");
  const [search, setSearch] = useState("");
  const shown = useMemo(() => (jobs ? filterJobs(jobs, status, search) : []), [jobs, status, search]);
  const counts = useMemo(() => countByStatus(jobs ?? []), [jobs]);

  const newJob = staff ? (
    <ButtonLink to="/app/jobs/new" icon="plus">
      New job
    </ButtonLink>
  ) : null;

  let body;
  if (loading && !jobs) body = <JobsSkeleton />;
  else if (!jobs) body = <PageError title="The jobs could not be loaded" message={error?.message} onRetry={retry} />;
  else if (jobs.length === 0)
    body = (
      <EmptyState title="No jobs yet" action={newJob}>
        {staff ? "Create your first job to get started." : "You are not assigned to a job yet."}
      </EmptyState>
    );
  else
    body = (
      <div className="flex min-w-0 flex-col gap-ds-sm">
        <div className="flex flex-wrap items-center gap-ds-sm">
          <Segmented
            aria-label="Status"
            options={STATUS_FILTERS.map((f) => ({ value: f.value, label: `${f.label} (${counts[f.value]})` }))}
            value={status}
            onChange={setStatus}
          />
          <Search aria-label="Search jobs by title" placeholder="Search by title" value={search} onChange={(e) => setSearch(e.target.value)} className="min-w-0 flex-1 sm:max-w-xs" />
        </div>
        {shown.length === 0 ? (
          <EmptyState title="No jobs match" icon="search">
            Try another status or a shorter search.
          </EmptyState>
        ) : (
          <JobsTable jobs={shown} staff={staff} />
        )}
      </div>
    );

  return (
    <div className="flex min-w-0 flex-col gap-ds-md">
      <PageHeader
        overline="Jobs"
        title="Jobs"
        description={staff ? "Every job, its status and how many people applied." : "The jobs you interview for."}
        actions={newJob}
      />
      {body}
    </div>
  );
}
