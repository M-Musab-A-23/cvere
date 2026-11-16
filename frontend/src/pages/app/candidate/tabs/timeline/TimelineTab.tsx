import { api } from "../../../../../api.js";
import { Button } from "../../../../../components/ui/Button";
import { Callout } from "../../../../../components/ui/Callout";
import { EmptyState } from "../../../../../components/ui/EmptyState";
import { Skeleton } from "../../../../../components/ui/Skeleton";
import useLoad from "../../../../../utils/useLoad.js";
import { Timeline, type TimelineEntry } from "./Timeline";

type Props = { applicationId: string; refreshKey?: number };

/** Everything that happened to this application, oldest first, from the audit log. */
export function TimelineTab({ applicationId, refreshKey }: Props) {
  const { data, error, loading, retry } = useLoad<TimelineEntry[]>(
    () => api.timeline(applicationId) as Promise<TimelineEntry[]>,
    [applicationId, refreshKey]
  );
  if (loading && !data) return <Skeleton className="h-40 w-full" />;
  if (!data) {
    return (
      <Callout tone="danger" title="The timeline could not be loaded" role="alert">
        <p className="m-0">{error?.message}</p>
        <Button className="mt-ds-xs" variant="secondary" icon="refresh" onClick={retry}>
          Try again
        </Button>
      </Callout>
    );
  }
  if (data.length === 0) {
    return (
      <EmptyState title="Nothing has happened yet" icon="clock">
        Events appear here as the application moves on.
      </EmptyState>
    );
  }
  return (
    <section aria-label="Timeline of this application" className="glass-card p-ds-lg">
      <Timeline entries={data} />
    </section>
  );
}
