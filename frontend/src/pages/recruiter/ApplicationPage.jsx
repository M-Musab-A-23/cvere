import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import Alert from "../../components/Alert.jsx";
import Button from "../../components/Button.jsx";
import DimensionTable from "../../components/DimensionTable.jsx";
import { queueLabel } from "../../components/QueueIndicator.jsx";
import { Loading } from "../../components/Spinner.jsx";
import VerdictBadge from "../../components/VerdictBadge.jsx";
import VerificationTab from "./VerificationTab.jsx";
import { api } from "../../api.js";
import { formatElapsed, parseServerDate } from "../../utils/format.js";
import useLoad from "../../utils/useLoad.js";

const SECTIONS = [
  ["education", "Education"],
  ["experience", "Experience"],
  ["projects", "Projects"],
  ["skills", "Skills"],
  ["credentials", "Certifications, publications and links"],
];
const IN_PROGRESS = ["pending", "running"];
const MODE_LABELS = {
  holistic: "Holistic",
  checklist: "Checklist",
  hybrid: "Hybrid (checklist + evidence features)",
};

function useElapsed(startedAt, active) {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    if (!active) return undefined;
    const start = parseServerDate(startedAt)?.getTime() ?? Date.now();
    const tick = () => setSeconds(Math.max(0, Math.floor((Date.now() - start) / 1000)));
    tick();
    const timer = setInterval(tick, 1000);
    return () => clearInterval(timer);
  }, [startedAt, active]);
  return seconds;
}

export function checkedBy(verifiedBy) {
  const list = Array.isArray(verifiedBy) ? verifiedBy : verifiedBy ? [verifiedBy] : [];
  return list.join(", ");
}

function EvidenceTab({ evidence }) {
  return (
    <div className="stack">
      {SECTIONS.map(([section, title]) => {
        const items = evidence.filter((e) => e.section === section);
        if (items.length === 0) return null;
        return (
          <section key={section} aria-label={title}>
            <h3>{title}</h3>
            <ul className="evidence-list">
              {items.map((item) => (
                <li key={item.claim_id}>
                  <VerdictBadge verdict={item.verdict} external={item.externally_supported} /> <span>{item.text}</span>
                  <div className="muted">
                    {item.reason}
                    {checkedBy(item.verified_by) && ` (checked by ${checkedBy(item.verified_by)})`}
                  </div>
                  {item.notes?.map((note) => (
                    <div key={note} className="muted">
                      Note: {note}
                    </div>
                  ))}
                </li>
              ))}
            </ul>
          </section>
        );
      })}
      {evidence.length === 0 && <p className="muted">No evidence records yet.</p>}
    </div>
  );
}

function FlagList({ flags }) {
  if (!flags.length) return null;
  return (
    <Alert variant="warning" title={`${flags.length} ${flags.length === 1 ? "flag" : "flags"} for review`}>
      <ul>
        {flags.map((flag, i) => (
          <li key={`${flag.type}-${i}`}>
            {flag.type === "ownership_check" && <span className="badge badge--warn">Check with candidate</span>}{" "}
            {flag.detail}
          </li>
        ))}
      </ul>
      <p className="muted">Flags are signals for you to look at. They never reject a candidate.</p>
    </Alert>
  );
}

export default function ApplicationPage() {
  const { applicationId } = useParams();
  const application = useLoad(() => api.application(applicationId), [applicationId]);
  const assessment = useLoad(() => api.assessment(applicationId), [applicationId]);
  const [tab, setTab] = useState("scores");
  const [identity, setIdentity] = useState(null);
  const [actionError, setActionError] = useState(null);
  const [busy, setBusy] = useState(null);

  const { data: result, reload } = assessment;
  const status = result?.status;
  const running = IN_PROGRESS.includes(status);
  const parsePending = application.data?.parse_status === "pending";

  // Parsing and assessment both run in the background; poll until they finish.
  const reloadAll = useCallback(() => {
    application.reload();
    reload();
  }, [application.reload, reload]);
  useEffect(() => {
    if (!running && !parsePending) return undefined;
    const timer = setInterval(reloadAll, 3000);
    return () => clearInterval(timer);
  }, [running, parsePending, reloadAll]);
  const elapsed = useElapsed(result?.started_at, running);

  async function showIdentity() {
    setActionError(null);
    setBusy("identity");
    try {
      setIdentity(await api.revealIdentity(applicationId));
    } catch (err) {
      setActionError(err.message);
    } finally {
      setBusy(null);
    }
  }

  async function reassess() {
    setActionError(null);
    setBusy("assess");
    try {
      await api.assess(applicationId);
      reload();
    } catch (err) {
      setActionError(err.message);
    } finally {
      setBusy(null);
    }
  }

  if ((application.loading && !application.data) || (assessment.loading && !result)) {
    return <Loading />;
  }
  const loadError = application.error || assessment.error;
  if (loadError && !application.data) return <Alert variant="error">{loadError.message}</Alert>;

  const app = application.data;
  const canAssess = ["parsed", "partial"].includes(app?.parse_status) && !running;
  const fit = result?.overall_fit;
  const hasScores = Boolean(result && result.dimensions.length > 0);
  const parsed = ["parsed", "partial"].includes(app?.parse_status);
  // Without scores (no rubric yet, or not assessed) the verification is still worth looking at.
  const tabs = hasScores
    ? [
        ["scores", "Dimensions"],
        ["evidence", "Evidence"],
        ["verification", "Verification"],
      ]
    : [["verification", "Verification"]];
  const activeTab = hasScores ? tab : "verification";

  return (
    <div className="stack">
      <p>
        <Link to={app ? `/recruiter/jobs/${app.job_id}` : "/recruiter/jobs"}>← Back to job</Link>
      </p>
      <div className="page-head">
        <div>
          <h1>{identity ? identity.name : `Candidate #${applicationId}`}</h1>
          {identity ? (
            <p className="muted">
              {identity.email}
              {identity.phone && ` · ${identity.phone}`}
            </p>
          ) : (
            <p className="muted">Identity is hidden so scores are not influenced by it.</p>
          )}
        </div>
        <div className="btn-row">
          {!identity && (
            <Button variant="secondary" small busy={busy === "identity"} onClick={showIdentity}>
              Show identity
            </Button>
          )}
          {identity && (
            <Button variant="secondary" small onClick={() => setIdentity(null)}>
              Hide identity
            </Button>
          )}
          <Button busy={busy === "assess"} disabled={!canAssess} onClick={reassess}>
            {status === "none" ? "Assess" : "Re-assess"}
          </Button>
        </div>
      </div>

      {actionError && <Alert variant="error">{actionError}</Alert>}
      {parsePending && (
        <Alert variant="info">
          The CV is still being parsed.
          {queueLabel(application.data, "parse") && <span> {queueLabel(application.data, "parse")}.</span>}
        </Alert>
      )}
      {running && (
        <Alert variant="info">
          Assessment {status === "pending" ? "queued" : "running"}
          {status === "pending" && queueLabel(application.data, "assess") && (
            <span> · {queueLabel(application.data, "assess")}</span>
          )}
          <span data-testid="elapsed"> · {formatElapsed(elapsed)}</span>
        </Alert>
      )}
      {status === "failed" && (
        <Alert variant="error" title="The last assessment failed">
          {result.error}
        </Alert>
      )}
      {status === "none" && !parsePending && (
        <Alert variant="info">This application has not been assessed yet.</Alert>
      )}

      {hasScores && (
        <>
          <section className="card summary" aria-label="Summary">
            <div>
              <div className="muted">Fit (adjusted)</div>
              <div className="summary__value" data-testid="fit-adjusted">
                {result.fit_adjusted == null ? "–" : `${Math.round(result.fit_adjusted)} / 100`}
              </div>
            </div>
            <div>
              <div className="muted">Overall fit</div>
              <div className="summary__value">{fit == null ? "–" : `${fit.toFixed(1)} / 5`}</div>
            </div>
            <div>
              <div className="muted">Coverage</div>
              <div className="summary__value">{Math.round((result.coverage ?? 0) * 100)}%</div>
            </div>
            <div>
              <div className="muted">Rubric</div>
              <div className="summary__value">v{result.rubric_version}</div>
            </div>
            <div>
              <div className="muted">Scoring mode</div>
              <div className="summary__value" data-testid="mode">
                {MODE_LABELS[result.mode] ?? result.mode ?? "–"}
              </div>
            </div>
            <p className="muted summary__note">
              Adjusted fit weighs every rubric dimension and counts one without evidence as 0, so it
              rewards evidence. Overall fit is the weighted mean of the scored dimensions only: low
              coverage means much of the rubric had too little evidence to score, so read it with
              that in mind.
            </p>
          </section>

          <FlagList flags={result.flags} />
        </>
      )}

      {parsed && (
        <>
          <div className="tabs" role="tablist">
            {tabs.map(([id, label]) => (
              <button
                key={id}
                type="button"
                role="tab"
                aria-selected={activeTab === id}
                className={`tab ${activeTab === id ? "tab--on" : ""}`.trim()}
                onClick={() => setTab(id)}
              >
                {label}
              </button>
            ))}
          </div>
          {activeTab === "scores" && <DimensionTable dimensions={result.dimensions} />}
          {activeTab === "evidence" && <EvidenceTab evidence={result.evidence} />}
          {activeTab === "verification" && (
            <VerificationTab applicationId={applicationId} canVerify={!running} onTick={reloadAll} />
          )}
        </>
      )}
      {hasScores && result.notes?.length > 0 && (
        <details>
          <summary>Assessment notes ({result.notes.length})</summary>
          <ul className="muted">
            {result.notes.map((note) => (
              <li key={note}>{note}</li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}
