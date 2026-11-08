import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Icon } from "../../../components/ui/Icon.tsx";
import Alert from "../../../components/Alert.jsx";
import Button from "../../../components/Button.jsx";
import DimensionTable from "../../../components/DimensionTable.jsx";
import { queueLabel } from "../../../components/QueueIndicator.jsx";
import { Loading } from "../../../components/Spinner.jsx";
import StatusBadge from "../../../components/StatusBadge.jsx";
import { api } from "../../../api.js";
import { STAFF, useAuth } from "../../../auth/AuthContext.jsx";
import { formatElapsed, parseServerDate } from "../../../utils/format.js";
import useLoad from "../../../utils/useLoad.js";
import DecisionModal from "../ranking/DecisionModal.jsx";
import { BandBar, Explanation, TIER_TONES } from "../ranking/RankingTab.jsx";
import { TIERS } from "../ranking/helpers.js";
import VerificationTab from "../VerificationTab.jsx";
import DecisionTab from "../decision/DecisionTab.jsx";
import CvTab from "./CvTab.jsx";
import InterviewsTab from "./InterviewsTab.jsx";
import NotesTab from "./NotesTab.jsx";
import TimelineTab from "./TimelineTab.jsx";
import { EvidenceList, FlagList, MODE_LABELS } from "./parts.jsx";

const IN_PROGRESS = ["pending", "running"];
const ACTION_LABELS = {
  shortlist: "Shortlist",
  reject: "Reject",
  undo: "Undo shortlist",
  undo_reject: "Undo rejection",
};
const STAGE_LABELS = {
  applied: "Applied",
  screened: "Screened",
  shortlisted: "Shortlisted",
  rejected: "Rejected",
  interview_scheduled: "Interview scheduled",
  interviewed: "Interviewed",
  decided: "Decided",
  decision_pending: "Offer pending approval",
  offered: "Offered",
  hired: "Hired",
  offer_declined: "Offer declined",
  on_hold: "On hold",
  withdrawn: "Withdrawn",
};
const STAFF_TABS = [
  ["overview", "Overview"],
  ["assessment", "Assessment"],
  ["verification", "Verification"],
  ["cv", "CV"],
  ["interviews", "Interviews"],
  ["decision", "Decision"],
  ["notes", "Notes"],
  ["timeline", "Timeline"],
];
const INTERVIEWER_TABS = [
  ["assessment", "Assessment"],
  ["verification", "Verification"],
  ["interviews", "Interviews"],
  ["notes", "Notes"],
];
export const SHORTCUTS = [
  ["j", "Next candidate in the ranking"],
  ["k", "Previous candidate in the ranking"],
  ["s", "Shortlist this candidate"],
  ["r", "Reject this candidate"],
  ["?", "Show or hide this list"],
];

export function labelFor(applicationId) {
  return `CV-${String(applicationId).padStart(6, "0")}`;
}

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

// j, k, s and r work anywhere on the page except while typing or while a dialog is open.
export function useShortcuts(actions) {
  useEffect(() => {
    function onKey(event) {
      if (event.metaKey || event.ctrlKey || event.altKey) return;
      const target = event.target;
      if (target && (/^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName) || target.isContentEditable)) return;
      if (document.querySelector('[role="dialog"]')) return;
      const action = actions[event.key];
      if (action) {
        event.preventDefault();
        action();
      }
    }
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [actions]);
}

function VerificationSummary({ applicationId }) {
  const { data } = useLoad(() => api.verification(applicationId), [applicationId]);
  if (!data) return null;
  if (data.status === "none") return <p className="muted">Verification: not run yet.</p>;
  const counts = data.counts ?? {};
  return (
    <p data-testid="verification-overview">
      <strong>Verification</strong> ({data.mode ?? "no mode"}): {counts.checks ?? 0} checks, {counts.supported ?? 0}{" "}
      supported, {counts.contradicted ?? 0} contradicted, {counts.unverifiable ?? 0} could not be checked.{" "}
      {counts.externally_supported > 0 && <>{counts.externally_supported} confirmed by an outside source.</>}
    </p>
  );
}

function ShortcutHelp({ open, onToggle }) {
  return (
    <div className="shortcut-help">
      <button
        type="button"
        className="btn btn--secondary btn--small"
        aria-expanded={open}
        aria-controls="shortcut-list"
        aria-label="Keyboard shortcuts"
        onClick={onToggle}
      >
        ?
      </button>
      {open && (
        <div id="shortcut-list" className="shortcut-help__panel card" role="note" aria-label="Keyboard shortcuts">
          <h3>Keyboard shortcuts</h3>
          <dl>
            {SHORTCUTS.map(([key, text]) => (
              <div key={key}>
                <dt>
                  <kbd>{key}</kbd>
                </dt>
                <dd>{text}</dd>
              </div>
            ))}
          </dl>
        </div>
      )}
    </div>
  );
}

export default function CandidatePage() {
  const { applicationId } = useParams();
  const { user } = useAuth();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const staff = STAFF.includes(user.role);
  const tabs = staff ? STAFF_TABS : INTERVIEWER_TABS;
  const tab = tabs.some(([id]) => id === params.get("tab")) ? params.get("tab") : tabs[0][0];

  const application = useLoad(() => api.application(applicationId), [applicationId]);
  const assessment = useLoad(() => api.assessment(applicationId), [applicationId]);
  const jobId = application.data?.job_id;
  const [version, setVersion] = useState(0); // bumped after a change so the side data reloads
  const job = useLoad(() => (jobId ? api.job(jobId) : Promise.resolve(null)), [jobId]);
  const board = useLoad(() => (jobId && staff ? api.board(jobId) : Promise.resolve(null)), [jobId, staff, version]);
  const ranking = useLoad(() => (jobId && staff ? api.ranking(jobId) : Promise.resolve(null)), [jobId, staff, version]);

  const [identity, setIdentity] = useState(null);
  const [decision, setDecision] = useState(null);
  const [decisionBusy, setDecisionBusy] = useState(false);
  const [decisionError, setDecisionError] = useState(null);
  const [notice, setNotice] = useState(null);
  const [actionError, setActionError] = useState(null);
  const [busy, setBusy] = useState(null);
  const [helpOpen, setHelpOpen] = useState(false);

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

  // What the board and the ranking know about this candidate.
  const app = application.data;
  const card = board.data?.cards.find((c) => String(c.application_id) === String(applicationId));
  const rankItem = ranking.data?.candidates.find((c) => String(c.application_id) === String(applicationId));
  const stage = card?.stage ?? app?.stage;
  const moves = board.data?.moves ?? [];
  const available = moves.filter((m) => m.from === stage);
  const label = labelFor(applicationId);
  const order = useMemo(
    () =>
      (board.data?.cards ?? [])
        .filter((c) => c.rank != null)
        .sort((a, b) => a.rank - b.rank)
        .map((c) => c.application_id),
    [board.data]
  );

  const go = useCallback(
    (step) => {
      const at = order.indexOf(Number(applicationId));
      const next = order[at + step];
      if (at >= 0 && next != null) navigate(`/recruiter/applications/${next}${params.get("tab") ? `?tab=${params.get("tab")}` : ""}`);
    },
    [order, applicationId, navigate, params]
  );

  const openDecision = useCallback(
    (name) => {
      setNotice(null);
      setDecisionError(null);
      if (!available.some((m) => m.decision === name)) {
        setNotice(`${ACTION_LABELS[name]} is not possible while the candidate is ${STAGE_LABELS[stage]?.toLowerCase() ?? stage}.`);
        return;
      }
      setDecision(name);
    },
    [available, stage]
  );

  const shortcuts = useMemo(
    () =>
      staff
        ? {
            j: () => go(1),
            k: () => go(-1),
            s: () => openDecision("shortlist"),
            r: () => openDecision("reject"),
            "?": () => setHelpOpen((open) => !open),
          }
        : { "?": () => setHelpOpen((open) => !open) },
    [staff, go, openDecision]
  );
  useShortcuts(shortcuts);

  async function confirmDecision(reason) {
    setDecisionBusy(true);
    setDecisionError(null);
    try {
      await api.decide(applicationId, decision, reason);
      setNotice(`${ACTION_LABELS[decision]}: recorded.`);
      setDecision(null);
      application.reload();
      setVersion((v) => v + 1);
    } catch (err) {
      setDecisionError(err.message);
    } finally {
      setDecisionBusy(false);
    }
  }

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

  const canAssess = staff && ["parsed", "partial"].includes(app?.parse_status) && !running;
  const fit = result?.overall_fit;
  const hasScores = Boolean(result && result.dimensions.length > 0);
  const parsed = ["parsed", "partial"].includes(app?.parse_status);
  const fitAdjusted = rankItem?.fit_adjusted ?? card?.fit_adjusted ?? result?.fit_adjusted;
  const tier = rankItem?.tier ?? card?.tier;

  return (
    <div className="stack candidate">
      <p>
        <Link
          to={app ? `/recruiter/jobs/${app.job_id}${staff ? "/board" : ""}` : "/recruiter/jobs"}
          className="link-icon"
        >
          <Icon name="arrow-left" />
          Back to {staff ? "the board" : "the job"}
        </Link>
      </p>
      <div className="page-head">
        <div>
          <h1>{identity ? identity.name : label}</h1>
          {identity ? (
            <p className="muted">
              {label} · {identity.email}
              {identity.phone && ` · ${identity.phone}`}
            </p>
          ) : (
            <p className="muted">Identity is hidden so scores are not influenced by it.</p>
          )}
          <ul className="meta candidate__facts">
            {job.data && (
              <li>
                <Link to={`/recruiter/jobs/${job.data.id}`}>{job.data.title}</Link>
              </li>
            )}
            {stage && (
              <li>
                <StatusBadge status={stage === "shortlisted" ? "approved" : stage === "rejected" ? "failed" : ""}>
                  {STAGE_LABELS[stage] ?? stage}
                </StatusBadge>
              </li>
            )}
            {tier && (
              <li>
                <span className={`badge ${TIER_TONES[tier] ? `badge--${TIER_TONES[tier]}` : ""}`.trim()}>
                  {TIERS[tier] ?? tier}
                </span>
              </li>
            )}
            {fitAdjusted != null && (
              <li data-testid="header-fit">
                Fit {Math.round(fitAdjusted)} / 100
                {rankItem?.band && ` (plausible range ${Math.round(rankItem.band[0])}–${Math.round(rankItem.band[1])})`}
              </li>
            )}
            {card?.suggested && <li className="badge badge--info">Suggested</li>}
          </ul>
        </div>
        <div className="btn-row">
          {staff && available.length > 0 && (
            <select
              aria-label="Stage actions"
              value=""
              onChange={(e) => e.target.value && openDecision(e.target.value)}
            >
              <option value="">Actions…</option>
              {available.map((m) => (
                <option key={m.decision} value={m.decision}>
                  {ACTION_LABELS[m.decision]}
                </option>
              ))}
            </select>
          )}
          {staff && !identity && (
            <Button variant="secondary" small busy={busy === "identity"} onClick={showIdentity}>
              Show identity
            </Button>
          )}
          {identity && (
            <Button variant="secondary" small onClick={() => setIdentity(null)}>
              Hide identity
            </Button>
          )}
          {staff && (
            <Button busy={busy === "assess"} disabled={!canAssess} onClick={reassess}>
              {status === "none" ? "Assess" : "Re-assess"}
            </Button>
          )}
          <ShortcutHelp open={helpOpen} onToggle={() => setHelpOpen((open) => !open)} />
        </div>
      </div>

      {actionError && <Alert variant="error">{actionError}</Alert>}
      {notice && <Alert variant="info">{notice}</Alert>}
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
      {status === "none" && !parsePending && <Alert variant="info">This application has not been assessed yet.</Alert>}

      <div className="tabs" role="tablist" aria-label="Candidate sections">
        {tabs.map(([id, text]) => (
          <button
            key={id}
            type="button"
            role="tab"
            aria-selected={tab === id}
            className={`tab ${tab === id ? "tab--on" : ""}`.trim()}
            onClick={() => setParams(id === tabs[0][0] ? {} : { tab: id }, { replace: true })}
          >
            {text}
          </button>
        ))}
      </div>

      {tab === "overview" && (
        <div className="stack" role="tabpanel" aria-label="Overview">
          {hasScores ? (
            <>
              <section className="card summary" aria-label="Summary">
                <div>
                  <div className="muted">Fit (adjusted)</div>
                  <div className="summary__value" data-testid="fit-adjusted">
                    {result.fit_adjusted == null ? "–" : `${Math.round(result.fit_adjusted)} / 100`}
                  </div>
                  {rankItem && <BandBar fit={rankItem.fit_adjusted} band={rankItem.band} />}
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
                  Adjusted fit weighs every rubric dimension and counts one without evidence as 0, so it rewards
                  evidence. Overall fit is the weighted mean of the scored dimensions only: low coverage means much of
                  the rubric had too little evidence to score, so read it with that in mind.
                </p>
              </section>
              <FlagList flags={result.flags} />
              {rankItem && (
                <section className="card" aria-label="Why this ranking">
                  <h2>
                    Rank {rankItem.rank} of {ranking.data.candidates.length}
                  </h2>
                  <Explanation item={rankItem} rankAbove={rankItem.rank > 1 ? rankItem.rank - 1 : null} />
                </section>
              )}
            </>
          ) : (
            <p className="muted">There are no scores to summarise yet.</p>
          )}
          {parsed && <VerificationSummary applicationId={applicationId} />}
        </div>
      )}
      {tab === "assessment" && (
        <div className="stack" role="tabpanel" aria-label="Assessment">
          {hasScores ? (
            <>
              <DimensionTable dimensions={result.dimensions} />
              <h2>Evidence</h2>
              <EvidenceList evidence={result.evidence} />
            </>
          ) : (
            <p className="muted">There are no scores yet.</p>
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
      )}
      {tab === "verification" && (
        <div role="tabpanel" aria-label="Verification">
          {parsed ? (
            <VerificationTab applicationId={applicationId} canVerify={staff && !running} onTick={reloadAll} />
          ) : (
            <p className="muted">The CV has not been read yet.</p>
          )}
        </div>
      )}
      {tab === "cv" && (
        <div role="tabpanel" aria-label="CV">
          <CvTab applicationId={applicationId} identity={identity} onShowIdentity={showIdentity} busy={busy === "identity"} />
        </div>
      )}
      {tab === "interviews" && (
        <div role="tabpanel" aria-label="Interviews">
          <InterviewsTab applicationId={applicationId} staff={staff} />
        </div>
      )}
      {tab === "decision" && (
        <div role="tabpanel" aria-label="Decision tab">
          <DecisionTab applicationId={applicationId} onChange={() => { setVersion((v) => v + 1); application.reload(); }} />
        </div>
      )}
      {tab === "notes" && (
        <div role="tabpanel" aria-label="Notes">
          <NotesTab applicationId={applicationId} onChange={() => setVersion((v) => v + 1)} />
        </div>
      )}
      {tab === "timeline" && (
        <div role="tabpanel" aria-label="Timeline">
          <TimelineTab applicationId={applicationId} refreshKey={version} />
        </div>
      )}

      {decision && (
        <DecisionModal
          decision={decision}
          items={[{ label, suggested: Boolean(card?.suggested), stage }]}
          busy={decisionBusy}
          error={decisionError}
          onCancel={() => setDecision(null)}
          onConfirm={confirmDecision}
        />
      )}
    </div>
  );
}
