import { ButtonLink } from "../../components/ui/Button";
import { EmptyState } from "../../components/ui/EmptyState";

/** A new install: no open jobs and nothing waiting. Says what to do first. */
export function DashboardEmpty() {
  return (
    <EmptyState
      title="No jobs yet"
      action={
        <ButtonLink to="/app/jobs/new" icon="plus">
          New job
        </ButtonLink>
      }
    >
      Create a job and publish it. Applications, rankings and anything that needs a decision show up here.
    </EmptyState>
  );
}
