import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../../../api.js";
import { CvSecurityMarker } from "../../../../components/app/CvSecurityMarker";
import { PageError } from "../../../../components/app/PageError";
import { Badge } from "../../../../components/ui/Badge";
import { Button } from "../../../../components/ui/Button";
import { Callout } from "../../../../components/ui/Callout";
import { EmptyState } from "../../../../components/ui/EmptyState";
import { Skeleton } from "../../../../components/ui/Skeleton";
import { SortHeader } from "../../../../components/ui/SortHeader";
import { useToast } from "../../../../components/ui/Toast";
import { formatDate } from "../../../../utils/format.js";
import { queueLabel } from "../../../../utils/queue";
import useLoad from "../../../../utils/useLoad.js";
import { stageLabel, stageTone } from "../../../../utils/stages";
import { labelFor } from "../../candidate/constants";
import { DEFAULT_SORT, nextSort, sortApplications, type ApplicationRow, type Sort, type SortKey } from "./sortApplications";
import { ScrollArea } from "../../../../components/ui/ScrollArea";

const POLL_MS = 5000;
const IN_PROGRESS = ["pending", "running"];
const TD = "px-5 py-[14px] align-middle text-body-s text-ink-secondary";

const COLUMNS: Array<{ key: SortKey; label: string; align?: "right" }> = [
  { key: "code", label: "Candidate" },
  { key: "stage", label: "Stage" },
  { key: "fit", label: "Fit", align: "right" },
  { key: "coverage", label: "Coverage", align: "right" },
  { key: "applied", label: "Applied" },
];

function Progress({ row }: { row: ApplicationRow }) {
  if (row.parse_status === "pending") return <span>Reading the CV{queueLabel(row, "parse") ? ` · ${queueLabel(row, "parse")}` : ""}</span>;
  if (row.parse_status === "failed" || row.parse_status === "partial") return <span>{row.parse_error ?? "The CV could not be read in full"}</span>;
  if (row.assessment_status && IN_PROGRESS.includes(row.assessment_status))
    return <span>Assessing{queueLabel(row, "assess") ? ` · ${queueLabel(row, "assess")}` : ""}</span>;
  if (row.verification_status === "done") return <span>{row.externally_supported} confirmed by an outside source</span>;
  return null;
}

/** A job's applications by blind code, never by name: stage, fit, coverage and when they applied,
 *  sortable by each. */
export function ApplicationsList({ jobId }: { jobId: number }) {
  const { data, error, loading, reload, retry } = useLoad<ApplicationRow[]>(() => api.jobApplications(jobId) as Promise<ApplicationRow[]>, [jobId]);
  const [sort, setSort] = useState<Sort>(DEFAULT_SORT);
  const rows = useMemo(() => (data ? sortApplications(data, sort) : null), [data, sort]);
  const [actionError, setActionError] = useState<string | null>(null);
  const [reparsing, setReparsing] = useState<number | null>(null);
  const toast = useToast();

  // Parsing, verifying and assessing run in the background; refresh while any of them is going.
  const pending = data?.some(
    (r) => r.parse_status === "pending" || IN_PROGRESS.includes(r.assessment_status ?? "") || IN_PROGRESS.includes(r.verification_status ?? "")
  );
  useEffect(() => {
    if (!pending) return undefined;
    const timer = setInterval(reload, POLL_MS);
    return () => clearInterval(timer);
  }, [pending, reload]);

  async function reparse(id: number) {
    setActionError(null);
    setReparsing(id);
    try {
      await api.reparse(id);
      toast.show({ message: `${labelFor(id)} is being read again` });
      reload();
    } catch (err) {
      setActionError((err as Error).message);
    } finally {
      setReparsing(null);
    }
  }

  if (loading && !rows) return <Skeleton className="h-48 w-full" />;
  if (!rows) return <PageError title="The applications could not be loaded" message={error?.message} onRetry={retry} />;
  if (rows.length === 0) {
    return (
      <EmptyState title="No applications yet" icon="users">
        Applications appear here once the job is published and people apply.
      </EmptyState>
    );
  }

  return (
    <section aria-label="Applications" className="flex min-w-0 flex-col gap-ds-sm">
      {actionError && (
        <Callout tone="danger" title="That did not work" role="alert">
          {actionError}
        </Callout>
      )}
      <div className="glass-card overflow-hidden p-0">
        <ScrollArea label="Applications, scrolls sideways">
          <table className="w-full min-w-[720px] border-collapse text-left">
            <caption className="sr-only">Applications, by blind code</caption>
            <thead>
              <tr className="border-b border-line-subtle bg-overlay">
                {COLUMNS.map((c) => (
                  <SortHeader
                    key={c.key}
                    label={c.label}
                    align={c.align}
                    direction={sort.key === c.key ? sort.direction : "none"}
                    onSort={() => setSort((s) => nextSort(s, c.key))}
                  />
                ))}
                <th scope="col" className="px-5 py-[10px] text-left text-label-s font-medium text-ink-muted">
                  Progress
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.id} className="border-b border-line-subtle transition-colors duration-fast last:border-b-0 hover:bg-overlay">
                  <td className={TD}>
                    <span className="inline-flex items-center gap-ds-xs">
                      <Link to={`/app/candidates/${row.id}`} className="focus-ring rounded-sm font-mono text-mono-s text-ink underline-offset-2 hover:underline">
                        {labelFor(row.id)}
                      </Link>
                      <CvSecurityMarker flags={row.parse_flags} />
                    </span>
                  </td>
                  <td className={TD}>
                    <Badge tone={stageTone(row.stage)}>{stageLabel(row.stage)}</Badge>
                  </td>
                  <td className={`${TD} text-right tabular-nums`}>{row.fit_adjusted == null ? "–" : <strong className="text-ink">{Math.round(row.fit_adjusted)}</strong>}</td>
                  <td className={`${TD} text-right tabular-nums`}>{row.coverage == null ? "–" : `${Math.round(row.coverage * 100)}%`}</td>
                  <td className={TD}>{formatDate(row.created_at)}</td>
                  <td className={TD}>
                    <span className="flex flex-wrap items-center gap-ds-xs text-label-s text-ink-muted">
                      <Progress row={row} />
                      {(row.parse_status === "failed" || row.parse_status === "partial") && (
                        <Button variant="ghost" loading={reparsing === row.id} onClick={() => reparse(row.id)} aria-label={`Reparse CV for ${labelFor(row.id)}`}>
                          Reparse
                        </Button>
                      )}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </ScrollArea>
      </div>
    </section>
  );
}
