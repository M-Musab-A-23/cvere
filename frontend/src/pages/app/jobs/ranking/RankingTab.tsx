import { useEffect, useMemo, useState } from "react";
import { api } from "../../../../api.js";
import { PageError } from "../../../../components/app/PageError";
import { Button, ButtonLink } from "../../../../components/ui/Button";
import { Callout } from "../../../../components/ui/Callout";
import { Checkbox } from "../../../../components/ui/Checkbox";
import { EmptyState } from "../../../../components/ui/EmptyState";
import { Select } from "../../../../components/ui/Select";
import { Skeleton } from "../../../../components/ui/Skeleton";
import { Toggle } from "../../../../components/ui/Toggle";
import { useToast } from "../../../../components/ui/Toast";
import { formatDate } from "../../../../utils/format.js";
import useLoad from "../../../../utils/useLoad.js";
import type { Decision } from "../../board/types";
import { ConsiderWithGaps } from "../../board/ConsiderWithGaps";
import type { RankItem } from "../../candidate/types";
import { ComparePanel } from "./ComparePanel";
import { DecisionModal } from "./DecisionModal";
import { RankingTable } from "./RankingTable";
import { stageLabel } from "../../../../utils/stages";
import { FILTER_STAGES, NO_FILTERS, TIERS, allowedFor, applyFilters, canCompare, type Filters } from "./rankingHelpers";

type RankingData = {
  created_at: string | null;
  rubric_version: number;
  mode?: string | null;
  shortlist_target: number;
  candidates: Array<RankItem & { name?: string | null; consider_with_gaps?: boolean; gaps?: string[] }>;
};

const ACTIONS: Array<[Decision, string]> = [
  ["shortlist", "Shortlist"],
  ["reject", "Reject"],
  ["undo", "Undo shortlist"],
  ["undo_reject", "Undo rejection"],
];

const DONE: Record<Decision, string> = {
  shortlist: "shortlisted",
  reject: "rejected",
  undo: "moved back to screened",
  undo_reject: "reopened",
};

function toggled(set: ReadonlySet<number>, id: number): Set<number> {
  const next = new Set(set);
  if (next.has(id)) next.delete(id);
  else next.add(id);
  return next;
}

/** The job's ranking, blinded by default. A person selects candidates and confirms every decision;
 *  nothing is decided on its own. */
export function RankingTab({ jobId }: { jobId: number }) {
  const [reveal, setReveal] = useState(false);
  const { data, error, loading, reload, retry } = useLoad<RankingData>(() => api.ranking(jobId, reveal) as Promise<RankingData>, [jobId, reveal]);
  const [filters, setFilters] = useState<Filters>(NO_FILTERS);
  const [selected, setSelected] = useState<Set<number>>(() => new Set());
  const [expanded, setExpanded] = useState<Set<number>>(() => new Set());
  const [pending, setPending] = useState<Decision | null>(null);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [comparing, setComparing] = useState<number[] | null>(null);
  const toast = useToast();

  const items = useMemo(() => data?.candidates ?? [], [data]);
  const visible = useMemo(() => applyFilters(items, filters), [items, filters]);
  const chosen = useMemo(() => items.filter((i) => selected.has(i.application_id)), [items, selected]);
  const names = useMemo(() => Object.fromEntries(items.map((i) => [i.application_id, i.name])), [items]);
  const missing = error?.status === 404;

  useEffect(() => setSelected(new Set()), [filters]);

  async function refresh() {
    setActionError(null);
    try {
      await api.refreshRanking(jobId);
      toast.show({ message: "Ranking refresh requested" });
      reload();
    } catch (err) {
      setActionError((err as Error).message);
    }
  }

  async function confirm(reason: string | undefined) {
    if (!pending) return;
    setBusy(true);
    setActionError(null);
    try {
      await api.bulkDecision(
        jobId,
        chosen.map((i) => i.application_id),
        pending,
        reason
      );
      toast.show({ message: `${chosen.length} ${chosen.length === 1 ? "candidate" : "candidates"} ${DONE[pending]}` });
      setPending(null);
      setSelected(new Set());
      reload();
    } catch (err) {
      setActionError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const head = (
    <div className="flex flex-wrap items-center justify-between gap-ds-sm">
      <div className="flex min-w-0 flex-col gap-1">
        <h2 className="text-h4 text-ink">Ranking</h2>
        <p className="m-0 text-body-s text-ink-muted" id="ranking-help">
          Tiers reflect evidence and uncertainty. Candidates marked tied are not meaningfully different.
        </p>
      </div>
      <div className="flex flex-wrap items-center gap-ds-sm">
        <Toggle label="Show candidate names" checked={reveal} onChange={setReveal} />
        <ButtonLink to={`/app/jobs/${jobId}/board`} variant="secondary" icon="board">
          Pipeline board
        </ButtonLink>
        <Button variant="secondary" icon="refresh" onClick={refresh}>
          Refresh ranking
        </Button>
      </div>
    </div>
  );

  if (loading && !data) {
    return (
      <section className="flex flex-col gap-ds-md" aria-label="Ranking">
        {head}
        <Skeleton className="h-64 w-full" />
      </section>
    );
  }

  return (
    <section className="flex min-w-0 flex-col gap-ds-md" aria-label="Ranking">
      {head}
      {actionError && !pending && (
        <Callout tone="danger" title="That did not work" role="alert">
          {actionError}
        </Callout>
      )}
      {error && !missing && !data && <PageError title="The ranking could not be loaded" message={error.message} onRetry={retry} />}
      {missing && (
        <EmptyState title="No ranking yet" icon="bar-chart">
          A ranking appears once at least one assessment for this job has finished.
        </EmptyState>
      )}
      {data && (
        <>
          <p className="m-0 text-label-s text-ink-muted">
            Ranked {formatDate(data.created_at)} · rubric version {data.rubric_version}
            {data.mode ? ` · ${data.mode} mode` : ""} · suggesting up to {data.shortlist_target} possible matches plus every strong match
          </p>
          <div className="glass-card flex flex-wrap items-end gap-ds-md p-ds-md" role="group" aria-label="Filters">
            <Select
              label="Tier"
              value={filters.tier}
              onChange={(e) => setFilters({ ...filters, tier: e.target.value })}
              options={[{ value: "", label: "All tiers" }, ...Object.entries(TIERS).map(([value, label]) => ({ value, label }))]}
            />
            <Select
              label="Stage"
              value={filters.stage}
              onChange={(e) => setFilters({ ...filters, stage: e.target.value })}
              options={[{ value: "", label: "All stages" }, ...FILTER_STAGES.map((value) => ({ value, label: stageLabel(value) }))]}
            />
            <Checkbox label="Has must-have gap" checked={filters.mustHaveGap} onChange={(e) => setFilters({ ...filters, mustHaveGap: e.target.checked })} />
            <Checkbox label="Has contradicted claim" checked={filters.contradicted} onChange={(e) => setFilters({ ...filters, contradicted: e.target.checked })} />
          </div>
          <div className="flex flex-wrap items-center gap-ds-xs" role="group" aria-label="Actions for selected candidates">
            {ACTIONS.map(([decision, label]) => (
              <Button
                key={decision}
                variant={decision === "reject" ? "danger" : "secondary"}
                disabled={!allowedFor(chosen, decision)}
                onClick={() => {
                  setActionError(null);
                  setPending(decision);
                }}
              >
                {label}
              </Button>
            ))}
            <Button variant="secondary" disabled={!canCompare(chosen.length)} onClick={() => setComparing(chosen.map((i) => i.application_id))}>
              Compare
            </Button>
            <span className="text-label-s text-ink-muted" aria-live="polite">
              {chosen.length} selected{!canCompare(chosen.length) && " · select 2 to 4 to compare"}
            </span>
          </div>
          {comparing && <ComparePanel jobId={jobId} ids={comparing} reveal={reveal} onClose={() => setComparing(null)} />}
          {visible.length === 0 ? (
            <EmptyState title="No candidates match these filters" icon="filter">
              Clear a filter to see more candidates.
            </EmptyState>
          ) : (
            <RankingTable
              items={items}
              visible={visible}
              selected={selected}
              expanded={expanded}
              names={reveal ? names : {}}
              onToggleSelect={(id) => setSelected((s) => toggled(s, id))}
              onToggleExpand={(id) => setExpanded((s) => toggled(s, id))}
            />
          )}
          <ConsiderWithGaps
            cards={items.map((i) => ({ ...i, label: names[i.application_id] && reveal ? (names[i.application_id] as string) : i.label, gaps: i.gaps ?? [] })) as never}
          />
        </>
      )}
      <DecisionModal decision={pending} items={chosen} busy={busy} error={actionError} onCancel={() => setPending(null)} onConfirm={confirm} />
    </section>
  );
}
