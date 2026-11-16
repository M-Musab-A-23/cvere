import { useEffect, useRef, useState } from "react";
import { api } from "../../../api.js";
import { Badge, VerdictBadge } from "../../../components/ui/Badge";
import { Button } from "../../../components/ui/Button";
import { Callout } from "../../../components/ui/Callout";
import { Skeleton } from "../../../components/ui/Skeleton";
import { formatDate } from "../../../utils/format.js";
import useLoad from "../../../utils/useLoad.js";
import type { VerificationData, VerificationResult } from "./types";
import { verifierLabel } from "./verifiers";

const IN_PROGRESS = ["pending", "running"];
const POLL_MS = 3000;

export const MODE_TEXT: Record<string, string> = {
  off: "Off: nothing was checked.",
  offline: "Offline: only checks that need no network were run (for example dates).",
  online: "Online: the public links the candidate gave and a few public APIs were checked.",
};

function Result({ result }: { result: VerificationResult }) {
  return (
    <li className="flex flex-col gap-1">
      <div className="flex flex-wrap items-center gap-2">
        <VerdictBadge verdict={result.verdict} />
        <strong className="text-label-m text-ink">{verifierLabel(result.verifier)}</strong>
        {result.verdict === "supported" && result.needs_network && (
          <Badge tone="success" noDot>
            Confirmed by an outside source
          </Badge>
        )}
      </div>
      <p className="m-0 text-body-s text-ink-secondary">{result.reason}</p>
      {result.evidence?.map((item) => (
        <p key={`${item.url}-${item.snippet}`} className="m-0 text-label-s text-ink-muted">
          <a href={item.url} target="_blank" rel="noopener noreferrer" className="focus-ring rounded-sm text-accent">
            {item.url}
          </a>
          {item.snippet && <> – {item.snippet}</>}
        </p>
      ))}
    </li>
  );
}

function RequestLog({ requests }: { requests: VerificationData["requests"] }) {
  return (
    <details className="text-body-s text-ink-secondary">
      <summary className="focus-ring cursor-pointer rounded-sm text-label-m text-ink">External request log ({requests.length})</summary>
      {requests.length === 0 ? (
        <p className="m-0 mt-2 text-ink-muted">No outside request was made.</p>
      ) : (
        <div className="mt-2 overflow-x-auto">
          <table className="w-full min-w-[560px] border-collapse text-left">
            <thead>
              <tr className="text-label-s text-ink-muted">
                <th scope="col">Time</th>
                <th scope="col">Check</th>
                <th scope="col">Domain</th>
                <th scope="col">Path</th>
                <th scope="col">Status</th>
                <th scope="col">ms</th>
              </tr>
            </thead>
            <tbody>
              {requests.map((r, i) => (
                <tr key={i}>
                  <td>{formatDate(r.at)}</td>
                  <td>{verifierLabel(r.verifier)}</td>
                  <td>{r.domain}</td>
                  <td>{r.path}</td>
                  <td>
                    {r.status ?? "failed"}
                    {r.cached && " (cached)"}
                    {r.error && <div className="text-ink-muted">{r.error}</div>}
                  </td>
                  <td>{r.elapsed_ms}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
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
      <ul className="m-0 flex list-none flex-col gap-ds-sm p-0" aria-label="Checked claims">
        {checked.map((claim) => (
          <li key={claim.claim_id} className="glass-card flex flex-col gap-2 p-ds-md" data-claim>
            <div className="flex flex-wrap items-center gap-2">
              {claim.verdict && <VerdictBadge verdict={claim.verdict} />}
              <span className="text-body-s text-ink">{claim.text}</span>
            </div>
            <ul className="m-0 flex list-none flex-col gap-2 p-0">
              {claim.results.map((r, i) => (
                <Result key={`${r.verifier}-${i}`} result={r} />
              ))}
            </ul>
          </li>
        ))}
      </ul>
      {data.status !== "none" && <RequestLog requests={data.requests ?? []} />}
    </section>
  );
}
