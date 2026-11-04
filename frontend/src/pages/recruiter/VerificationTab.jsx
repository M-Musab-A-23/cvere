import { useEffect, useRef, useState } from "react";
import Alert from "../../components/Alert.jsx";
import Button from "../../components/Button.jsx";
import { Loading } from "../../components/Spinner.jsx";
import StatusBadge from "../../components/StatusBadge.jsx";
import VerdictBadge from "../../components/VerdictBadge.jsx";
import { api } from "../../api.js";
import { formatDate } from "../../utils/format.js";
import useLoad from "../../utils/useLoad.js";

const IN_PROGRESS = ["pending", "running"];
const POLL_MS = 3000;

export const MODE_TEXT = {
  off: "Off: nothing was checked.",
  offline: "Offline: only checks that need no network were run (for example dates).",
  online: "Online: the public links the candidate gave and a few public APIs were checked.",
};

const VERIFIER_LABELS = {
  date_consistency: "Date check",
  linkedin: "LinkedIn",
  github_profile: "GitHub profile",
  github_repo: "GitHub repository",
  skill_from_code: "Skill from code",
  link_liveness: "Link check",
  certificate: "Certificate",
  publication: "Publication",
};

export function verifierLabel(name) {
  return VERIFIER_LABELS[name] ?? name;
}

function Result({ result }) {
  return (
    <li className="verification-result">
      <VerdictBadge verdict={result.verdict} external={result.verdict === "supported" && result.needs_network} />{" "}
      <strong>{verifierLabel(result.verifier)}</strong>
      <div className="muted">{result.reason}</div>
      {result.evidence?.map((item) => (
        <div key={`${item.url}-${item.snippet}`} className="muted">
          <a href={item.url} target="_blank" rel="noopener noreferrer">
            {item.url}
          </a>
          {item.snippet && <> – {item.snippet}</>}
        </div>
      ))}
    </li>
  );
}

function RequestLog({ requests }) {
  return (
    <details>
      <summary>External request log ({requests.length})</summary>
      {requests.length === 0 ? (
        <p className="muted">No outside request was made.</p>
      ) : (
        <div className="table-wrap">
          <table className="data request-log">
            <thead>
              <tr>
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
                    {r.error && <div className="muted">{r.error}</div>}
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

// Per-claim checks against public sources, with a Re-verify button. `onTick` lets the page refresh
// the assessment, which is re-run after every verification.
export default function VerificationTab({ applicationId, canVerify = true, onTick }) {
  const { data, error, loading, reload } = useLoad(() => api.verification(applicationId), [applicationId]);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState(null);
  const running = IN_PROGRESS.includes(data?.status);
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
      setActionError(err.message);
    } finally {
      setBusy(false);
    }
  }

  if (loading && !data) return <Loading />;
  if (error && !data) return <Alert variant="error">{error.message}</Alert>;

  const counts = data.counts ?? {};
  const checked = data.claims.filter((c) => c.results.length > 0);
  return (
    <section className="stack" aria-label="Verification">
      <div className="page-head">
        <div>
          <h3>Verification</h3>
          {data.status === "none" ? (
            <p className="muted">Claims have not been verified yet.</p>
          ) : (
            <p data-testid="verification-summary">
              <StatusBadge status={data.status} />{" "}
              <span className="muted">
                {MODE_TEXT[data.mode] ?? data.mode}
                {data.finished_at && ` Finished ${formatDate(data.finished_at)}.`}
              </span>
            </p>
          )}
        </div>
        <Button variant="secondary" small busy={busy || running} disabled={!canVerify || running} onClick={reverify}>
          {running ? "Verifying…" : "Re-verify"}
        </Button>
      </div>
      {actionError && <Alert variant="error">{actionError}</Alert>}
      {data.status === "failed" && (
        <Alert variant="error" title="The last verification failed">
          {data.error} Claims keep the verdicts from the CV alone; failed checks never count against a candidate.
        </Alert>
      )}
      {data.status === "skipped" && (
        <Alert variant="info">Verification is switched off, so no claim was checked against an outside source.</Alert>
      )}
      {data.status === "done" && (
        <p className="muted" data-testid="verification-counts">
          {counts.checks ?? 0} checks: {counts.supported ?? 0} supported, {counts.partly_supported ?? 0} partly supported,{" "}
          {counts.contradicted ?? 0} contradicted, {counts.unverifiable ?? 0} unverifiable.{" "}
          {counts.externally_supported ?? 0} claims confirmed by an outside source.
        </p>
      )}

      {checked.length === 0 && data.status !== "none" && !running && (
        <p className="muted">No claim has a recorded check.</p>
      )}
      <ul className="evidence-list" aria-label="Checked claims">
        {checked.map((claim) => (
          <li key={claim.claim_id} className="verification-claim">
            {claim.verdict && <VerdictBadge verdict={claim.verdict} />} <span>{claim.text}</span>
            <ul>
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
