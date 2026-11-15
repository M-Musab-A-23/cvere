import { api } from "../../../api.js";
import { STAFF, useAuth } from "../../../auth/AuthContext.jsx";
import { Redirect } from "../../../components/Redirect";
import { Button, ButtonLink } from "../../../components/ui/Button";
import { Callout } from "../../../components/ui/Callout";
import { EmptyState } from "../../../components/ui/EmptyState";
import { Skeleton } from "../../../components/ui/Skeleton";
import useLoad from "../../../utils/useLoad.js";
import { latestOpenJob } from "./jobs";
import type { JobSummary } from "./types";

/** /app/pipeline: the board of the most recently opened job, or an empty state when none is open. */
export default function PipelinePage() {
  const { user } = useAuth();
  const { data, error, loading, retry } = useLoad<JobSummary[]>(() => api.jobs() as Promise<JobSummary[]>, []);

  if (data) {
    const job = latestOpenJob(data);
    if (job) return <Redirect to={`/app/jobs/${job.id}/board`} />;
    const canCreate = STAFF.includes(user?.role ?? "");
    return (
      <EmptyState
        icon="board"
        title="No open jobs"
        action={
          canCreate ? (
            <ButtonLink to="/app/jobs/new" icon="plus">
              New job
            </ButtonLink>
          ) : undefined
        }
      >
        The pipeline board shows the candidates of one open job. Publish a job and its board appears here.
      </EmptyState>
    );
  }
  if (error && !loading) {
    return (
      <Callout tone="danger" title="The pipeline could not be loaded" role="alert">
        <p>{error.message}</p>
        <Button variant="secondary" icon="refresh" onClick={retry} className="mt-ds-xs">
          Try again
        </Button>
      </Callout>
    );
  }
  return (
    <div role="status" aria-label="Loading the pipeline" className="flex flex-col gap-ds-md">
      <Skeleton className="h-8 w-64" />
      <Skeleton className="h-[320px] !rounded-card" />
    </div>
  );
}
