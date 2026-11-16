import { useEffect, useRef, useState } from "react";
import { api } from "../../../api.js";
import { Badge } from "../../../components/ui/Badge";
import { Button } from "../../../components/ui/Button";
import { Callout } from "../../../components/ui/Callout";
import { Skeleton } from "../../../components/ui/Skeleton";
import { Table, TableBody, TableCell, TableHeadCell, TableHeader, TableRow } from "../../../components/ui/Table";
import { formatDate } from "../../../utils/format.js";
import useLoad from "../../../utils/useLoad.js";
import { ClaimGroups } from "./ClaimGroups";
import type { VerificationData } from "./types";
import { verifierLabel } from "./verifiers";

const IN_PROGRESS = ["pending", "running"];
const POLL_MS = 3000;

export const MODE_TEXT: Record<string, string> = {
  off: "Off: nothing was checked.",
  offline: "Offline: only checks that need no network were run (for example dates).",
  online: "Online: the public links the candidate gave and a few public APIs were checked.",
};

function RequestLog({ requests }: { requests: VerificationData["requests"] }) {
  return (
    <details className="text-body-s text-ink-secondary">
      <summary className="focus-ring cursor-pointer rounded-sm text-label-m text-ink">External request log ({requests.length})</summary>
      {requests.length === 0 ? (
        <p className="m-0 mt-2 text-ink-muted">No outside request was made.</p>
      ) : (
        <Table caption="External requests made during verification" className="mt-2">
          <TableHeader>
            <TableHeadCell>Time</TableHeadCell>
            <TableHeadCell>Check</TableHeadCell>
            <TableHeadCell>Domain</TableHeadCell>
            <TableHeadCell>Path</TableHeadCell>
            <TableHeadCell>Status</TableHeadCell>
            <TableHeadCell>ms</TableHeadCell>
          </TableHeader>
          <TableBody>
            {requests.map((r, i) => (
              <TableRow key={i}>
                <TableCell>{formatDate(r.at)}</TableCell>
                <TableCell>{verifierLabel(r.verifier)}</TableCell>
                <TableCell>{r.domain}</TableCell>
                <TableCell className="font-mono text-mono-s">{r.path}</TableCell>
                <TableCell>
                  {r.status ?? "failed"}
                  {r.cached && " (cached)"}
                  {r.error && <div className="text-ink-muted">{r.error}</div>}
                </TableCell>
                <TableCell>{r.elapsed_ms}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
    </details>
  );
}

type Props = {
  applicationId: string;
  /** Staff may start a verification again; an interviewer only reads. */
  canVerify?: boolean;
  /** Called after each poll and after a verification ends, so the page can read the assessment again:
   *  it is re-run after every verification. */
  onTick?: () => void;
};

/** Per-claim checks against public sources, with a Re-verify button. */
export default function VerificationTab({ applicationId, canVerify = true, onTick }: Props) {
  const { data, error, loading, reload } = useLoad<VerificationData>(
    () => api.verification(applicationId) as Promise<VerificationData>,
    [applicationId]
  );
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const running = data ? IN_PROGRESS.includes(data.status) : false;
  const wasRunning = useRef(false);

  useEffect(() => {
    if (!running) return undefined;
    const timer = setInterval(() => {
      reload();
      onTick?.();
    }, POLL_MS);
    return () => clearInterval(timer);
  }, [running, reload, onTick]);

  useEffect(() => {
    // The assessment is re-run when a verification ends; refresh it once more.
    if (wasRunning.current && !running) onTick?.();
    wasRunning.current = running;
  }, [running, onTick]);

  async function reverify() {
    setActionError(null);
    setBusy(true);
    try {
      await api.verify(applicationId);
      reload();
      onTick?.();
    } catch (err) {
      setActionError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  if (loading && !data) return <Skeleton className="h-40 w-full" />;
  if (!data) {
    return (
      <Callout tone="danger" title="Verification could not be loaded" role="alert">
        {error?.message}
      </Callout>
    );
  }

  const counts = data.counts ?? {};
  const checked = data.claims.filter((c) => c.results.length > 0);
  return (
    <section className="flex flex-col gap-ds-md" aria-label="Verification">
      <div className="flex flex-wrap items-start justify-between gap-ds-sm">
        <div className="flex min-w-0 flex-col gap-1">
          <h2 className="text-h4 text-ink">Verification</h2>
          {data.status === "none" ? (
            <p className="m-0 text-body-s text-ink-muted">Claims have not been verified yet.</p>
          ) : (
            <p className="m-0 text-body-s text-ink-muted" data-testid="verification-summary">
              <Badge tone={data.status === "failed" ? "danger" : data.status === "done" ? "success" : "neutral"}>{data.status}</Badge>{" "}
              {(data.mode && MODE_TEXT[data.mode]) ?? data.mode}
              {data.finished_at && ` Finished ${formatDate(data.finished_at)}.`}
            </p>
          )}
        </div>
        <Button variant="secondary" icon="refresh" loading={busy || running} disabled={!canVerify || running} onClick={reverify}>
          {running ? "Verifying…" : "Re-verify"}
        </Button>
      </div>
      {actionError && (
        <Callout tone="danger" title="That did not work" role="alert">
          {actionError}
        </Callout>
      )}
      {data.status === "failed" && (
        <Callout tone="danger" title="The last verification failed" role="alert">
          {data.error} Claims keep the verdicts from the CV alone; failed checks never count against a candidate.
        </Callout>
      )}
      {data.status === "skipped" && (
        <Callout tone="info" title="Verification is switched off">
          Verification is switched off, so no claim was checked against an outside source.
        </Callout>
      )}
      {data.status === "done" && (
        <p className="m-0 text-body-s text-ink-secondary" data-testid="verification-counts">
          {counts.checks ?? 0} checks: {counts.supported ?? 0} supported, {counts.partly_supported ?? 0} partly supported,{" "}
          {counts.contradicted ?? 0} contradicted, {counts.unverifiable ?? 0} unverifiable. {counts.externally_supported ?? 0} claims
          confirmed by an outside source.
        </p>
      )}

      {checked.length === 0 && data.status !== "none" && !running && (
        <p className="m-0 text-body-s text-ink-muted">No claim has a recorded check.</p>
      )}
      <ClaimGroups claims={data.claims} />
      {data.status !== "none" && <RequestLog requests={data.requests ?? []} />}
    </section>
  );
}
