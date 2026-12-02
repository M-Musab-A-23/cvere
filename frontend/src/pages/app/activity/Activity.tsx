import { useState, type FormEvent } from "react";
import { api } from "../../../api.js";
import { PageError } from "../../../components/app/PageError";
import { PageHeader } from "../../../components/app/PageHeader";
import { Button, ButtonLink } from "../../../components/ui/Button";
import { Callout } from "../../../components/ui/Callout";
import { EmptyState } from "../../../components/ui/EmptyState";
import { Input } from "../../../components/ui/Input";
import { Select } from "../../../components/ui/Select";
import { Skeleton } from "../../../components/ui/Skeleton";
import useLoad from "../../../utils/useLoad.js";
import { ActivityTable } from "./ActivityTable";
import { NO_FILTERS, PAGE_SIZE, actionLabel, filtersActive, rangeProblem, type ActivityPage, type Filters } from "./activityFilters";

type Options = { actions: string[]; actors: Array<{ id: number; name: string }> };

/** /app/activity (staff): the audit log with filters, pages and a CSV export. */
export default function Activity() {
  const [draft, setDraft] = useState<Filters>(NO_FILTERS);
  const [filters, setFilters] = useState<Filters>(NO_FILTERS);
  const [page, setPage] = useState(1);
  const options = useLoad<Options>(() => api.activityFilters() as Promise<Options>, []);
  const jobs = useLoad<Array<{ id: number; title: string }>>(() => api.jobs() as Promise<Array<{ id: number; title: string }>>, []);
  const { data, error, loading, retry } = useLoad<ActivityPage>(
    () => api.activity({ ...filters, page, page_size: PAGE_SIZE }) as Promise<ActivityPage>,
    [filters, page]
  );
  const problem = rangeProblem(draft);
  const set = (patch: Partial<Filters>) => setDraft((d) => ({ ...d, ...patch }));

  function apply(event: FormEvent) {
    event.preventDefault();
    if (problem) return;
    setPage(1);
    setFilters(draft);
  }
  function clear() {
    setDraft(NO_FILTERS);
    setFilters(NO_FILTERS);
    setPage(1);
  }

  let body;
  if (loading && !data) {
    body = (
      <div role="status" aria-label="Loading the activity log" className="glass-card flex flex-col gap-ds-sm p-ds-lg">
        {Array.from({ length: 6 }, (_, i) => (
          <Skeleton key={i} className="h-10 w-full" />
        ))}
      </div>
    );
  } else if (!data) {
    body = <PageError title="The activity log could not be loaded" message={error?.message} onRetry={retry} />;
  } else if (data.items.length === 0) {
    body = (
      <EmptyState
        title={filtersActive(filters) ? "Nothing matches these filters" : "Nothing has happened yet"}
        icon="activity"
        action={
          filtersActive(filters) ? (
            <Button variant="secondary" onClick={clear}>
              Clear filters
            </Button>
          ) : undefined
        }
      />
    );
  } else {
    body = (
      <>
        <p className="m-0 text-label-s text-ink-muted" aria-live="polite">
          {data.total} {data.total === 1 ? "entry" : "entries"}
        </p>
        <ActivityTable rows={data.items} />
        <nav aria-label="Pages" className="flex flex-wrap items-center gap-ds-sm">
          <Button variant="secondary" icon="chevron-left" disabled={page <= 1} onClick={() => setPage(page - 1)}>
            Previous
          </Button>
          <span className="text-label-m tabular-nums text-ink">
            Page {data.page} of {data.pages}
          </span>
          <Button variant="secondary" disabled={page >= data.pages} onClick={() => setPage(page + 1)}>
            Next
          </Button>
        </nav>
      </>
    );
  }

  return (
    <div className="flex min-w-0 flex-col gap-ds-md">
      <PageHeader
        overline="Insight"
        title="Activity"
        description="Everything people and the system did, newest first. Identity reveals are marked."
        actions={
          <ButtonLink to={api.activityCsvUrl(filters)} variant="secondary" icon="download" reloadDocument download>
            Export CSV
          </ButtonLink>
        }
      />
      <form onSubmit={apply} aria-label="Filter the activity log" className="glass-card grid items-end gap-ds-sm p-ds-md sm:grid-cols-2 lg:grid-cols-[repeat(3,minmax(0,1fr))_repeat(2,minmax(9.5rem,1fr))_auto]">
        <Select
          label="Who"
          value={draft.actor_id}
          onChange={(e) => set({ actor_id: e.target.value })}
          options={[{ value: "", label: "Anyone" }, ...(options.data?.actors ?? []).map((a) => ({ value: String(a.id), label: a.name }))]}
        />
        <Select
          label="Action"
          value={draft.action}
          onChange={(e) => set({ action: e.target.value })}
          options={[{ value: "", label: "Any action" }, ...(options.data?.actions ?? []).map((a) => ({ value: a, label: actionLabel(a) }))]}
        />
        <Select
          label="Job"
          value={draft.job_id}
          onChange={(e) => set({ job_id: e.target.value })}
          options={[{ value: "", label: "Any job" }, ...(jobs.data ?? []).map((j) => ({ value: String(j.id), label: j.title }))]}
        />
        <Input label="From" type="date" value={draft.date_from} onChange={(e) => set({ date_from: e.target.value })} />
        <Input label="To" type="date" value={draft.date_to} onChange={(e) => set({ date_to: e.target.value })} error={problem ?? undefined} />
        <div className="flex gap-ds-xs">
          <Button type="submit" disabled={Boolean(problem)}>
            Apply filters
          </Button>
          <Button variant="ghost" onClick={clear}>
            Clear
          </Button>
        </div>
      </form>
      {problem && (
        <Callout tone="warning" title="Check the dates">
          {problem}
        </Callout>
      )}
      {body}
    </div>
  );
}
