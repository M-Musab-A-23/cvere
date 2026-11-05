import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import Alert from "../../components/Alert.jsx";
import Button from "../../components/Button.jsx";
import EmptyState from "../../components/EmptyState.jsx";
import { Loading } from "../../components/Spinner.jsx";
import { api } from "../../api.js";
import { useAuth } from "../../auth/AuthContext.jsx";
import { formatDate } from "../../utils/format.js";
import useLoad from "../../utils/useLoad.js";

const POLL_MS = 10000;
const FLAG_LABELS = {
  must_have_gap: "Must-have gap",
  ownership_check: "Ownership check",
  contradicted_claim: "Contradicted claim",
};
const KIND_LABELS = {
  parse: "Reading a CV",
  rubric: "Generating a rubric",
  verify: "Verifying claims",
  assess: "Assessing a CV",
  rank: "Ranking",
  interview_kit: "Preparing an interview kit",
  expire_offers: "Checking offer deadlines",
};
const STAGE_COLUMNS = [
  ["applied", "Applied"],
  ["screened", "Screened"],
  ["shortlisted", "Shortlisted"],
  ["rejected", "Rejected"],
];

export function closingText(days) {
  if (days == null) return "No closing date";
  if (days < 0) return `Closed ${-days} ${-days === 1 ? "day" : "days"} ago`;
  if (days === 0) return "Closes today";
  return `Closes in ${days} ${days === 1 ? "day" : "days"}`;
}

function JobCard({ job }) {
  return (
    <article className="card job-tile" aria-label={job.title}>
      <h3>
        <Link to={`/recruiter/jobs/${job.id}/board`}>{job.title}</Link>
      </h3>
      <p className={`muted ${job.days_until_closing != null && job.days_until_closing <= 3 ? "job-tile__soon" : ""}`}>
        {closingText(job.days_until_closing)}
        {job.closes_at && ` (${formatDate(job.closes_at)})`}
      </p>
      <dl className="stage-counts">
        {STAGE_COLUMNS.map(([key, label]) => (
          <div key={key}>
            <dt>{label}</dt>
            <dd data-testid={`count-${job.id}-${key}`}>{job.counts[key]}</dd>
          </div>
        ))}
      </dl>
      {job.suggested_undecided > 0 ? (
        <p>
          <span className="badge badge--info">Suggested</span>{" "}
          <Link to={`/recruiter/jobs/${job.id}/board`}>
            {job.suggested_undecided} {job.suggested_undecided === 1 ? "candidate" : "candidates"} to decide
          </Link>
        </p>
      ) : (
        <p className="muted">No suggested candidates waiting.</p>
      )}
      <div className="btn-row">
        <Button to={`/recruiter/jobs/${job.id}/board`} small>
          Board
        </Button>
        <Button to={`/recruiter/jobs/${job.id}?tab=ranking`} small variant="secondary">
          Ranking
        </Button>
      </div>
    </article>
  );
}

function Attention({ attention, isAdmin, onRetry, retrying, retryError }) {
  const { rubrics, flagged, failed_jobs: failed, parse_failed: parseFailed } = attention;
  const offers = attention.offers_awaiting_approval ?? [];
  const againstPanel = attention.against_panel ?? [];
  const oldHolds = attention.old_holds ?? [];
  const reviews = attention.review_requests ?? [];
  const fairness = attention.fairness_flags ?? [];
  const nothing =
    !rubrics.length &&
    !flagged.length &&
    !failed.length &&
    !parseFailed.length &&
    !offers.length &&
    !againstPanel.length &&
    !oldHolds.length &&
    !reviews.length &&
    !fairness.length;
  return (
    <section className="card" aria-labelledby="attention-heading">
      <h2 id="attention-heading">Needs attention</h2>
      {nothing && <p className="muted">Nothing needs attention.</p>}
      {retryError && <Alert variant="error">{retryError}</Alert>}
      {offers.length > 0 && (
        <div>
          <h3>Offers waiting for your approval</h3>
          <ul className="attention-list">
            {offers.map((o) => (
              <li key={o.decision_id}>
                <Link to="/recruiter/approvals">{o.label}</Link> for {o.job_title}, proposed by {o.proposed_by}
                {o.own && <span className="muted"> (yours: another admin has to approve it)</span>}
              </li>
            ))}
          </ul>
        </div>
      )}
      {fairness.length > 0 && (
        <div>
          <h3>Fairness flags</h3>
          <ul className="attention-list">
            {fairness.map((f) => (
              <li key={f.job_id}>
                <Link to={`/recruiter/fairness?job=${f.job_id}`}>{f.job_title}</Link>: {f.flag_count} flag
                {f.flag_count > 1 ? "s" : ""} in the fairness report ({f.attributes.join(", ")})
              </li>
            ))}
          </ul>
        </div>
      )}
      {reviews.length > 0 && (
        <div>
          <h3>Review requests</h3>
          <ul className="attention-list">
            {reviews.map((r) => (
              <li key={r.review_id}>
                <Link to="/recruiter/reviews">{r.label}</Link> for {r.job_title}: a candidate asks for a human review
              </li>
            ))}
          </ul>
        </div>
      )}
      {againstPanel.length > 0 && (
        <div>
          <h3>Decisions against the panel</h3>
          <ul className="attention-list">
            {againstPanel.map((d) => (
              <li key={d.decision_id}>
                <Link to={`/recruiter/applications/${d.application_id}?tab=decision`}>{d.label}</Link> for {d.job_title}:{" "}
                <span className="badge badge--warn">Against panel</span> {d.outcome} proposed by {d.proposed_by}
              </li>
            ))}
          </ul>
        </div>
      )}
      {oldHolds.length > 0 && (
        <div>
          <h3>On hold for more than a week</h3>
          <ul className="attention-list">
            {oldHolds.map((d) => (
              <li key={d.decision_id}>
                <Link to={`/recruiter/applications/${d.application_id}?tab=decision`}>{d.label}</Link> for {d.job_title}, since{" "}
                {formatDate(d.proposed_at)}
              </li>
            ))}
          </ul>
        </div>
      )}
      {rubrics.length > 0 && (
        <div>
          <h3>Rubrics awaiting approval</h3>
          <ul className="attention-list">
            {rubrics.map((r) => (
              <li key={r.rubric_id}>
                <Link to={`/recruiter/jobs/${r.job_id}`}>{r.job_title}</Link>: rubric version {r.version} is a draft
              </li>
            ))}
          </ul>
        </div>
      )}
      {flagged.length > 0 && (
        <div>
          <h3>Flagged candidates not yet decided</h3>
          <ul className="attention-list">
            {flagged.map((f) => (
              <li key={f.application_id}>
                <Link to={`/recruiter/applications/${f.application_id}`}>{f.label}</Link> for {f.job_title}:{" "}
                {f.flags.map((flag) => (
                  <span key={flag} className="badge badge--warn">
                    {FLAG_LABELS[flag] ?? flag}
                  </span>
                ))}
              </li>
            ))}
          </ul>
        </div>
      )}
      {parseFailed.length > 0 && (
        <div>
          <h3>CVs that could not be read</h3>
          <ul className="attention-list">
            {parseFailed.map((p) => (
              <li key={p.application_id}>
                <Link to={`/recruiter/applications/${p.application_id}`}>{p.label}</Link> for {p.job_title}
              </li>
            ))}
          </ul>
        </div>
      )}
      {failed.length > 0 && (
        <div>
          <h3>Failed background jobs</h3>
          <ul className="attention-list">
            {failed.map((job) => (
              <li key={job.id}>
                <strong>{KIND_LABELS[job.kind] ?? job.kind}</strong>
                {job.application_id && (
                  <>
                    {" "}
                    (<Link to={`/recruiter/applications/${job.application_id}`}>CV-{String(job.application_id).padStart(6, "0")}</Link>)
                  </>
                )}
                : {job.error ?? "failed"}{" "}
                {isAdmin ? (
                  <Button small variant="secondary" busy={retrying === job.id} onClick={() => onRetry(job.id)}>
                    Retry
                  </Button>
                ) : (
                  <span className="muted">(an admin can retry it)</span>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}

function QueuePanel({ queue }) {
  const running = queue.running ?? [];
  const kinds = Object.entries(queue.by_kind ?? {});
  return (
    <section className="card" aria-labelledby="queue-heading">
      <h2 id="queue-heading">Queue</h2>
      {running.length === 0 ? (
        <p className="muted">Nothing is running.</p>
      ) : (
        <ul>
          {running.map((job) => (
            <li key={job.id}>
              Running: {KIND_LABELS[job.kind] ?? job.kind} ({Math.round(job.elapsed_seconds)} s)
            </li>
          ))}
        </ul>
      )}
      <table className="data">
        <thead>
          <tr>
            <th scope="col">Kind</th>
            <th scope="col">Queued</th>
            <th scope="col">Running</th>
            <th scope="col">Done</th>
            <th scope="col">Failed</th>
          </tr>
        </thead>
        <tbody>
          {kinds.map(([kind, counts]) => (
            <tr key={kind}>
              <th scope="row">{KIND_LABELS[kind] ?? kind}</th>
              <td>{counts.queued}</td>
              <td>{counts.running}</td>
              <td>{counts.done}</td>
              <td>{counts.failed}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

export default function Dashboard() {
  const { user } = useAuth();
  const { data, error, loading, reload } = useLoad(() => api.dashboard(), []);
  const [retrying, setRetrying] = useState(null);
  const [retryError, setRetryError] = useState(null);

  useEffect(() => {
    const timer = setInterval(reload, POLL_MS);
    return () => clearInterval(timer);
  }, [reload]);

  async function retry(jobId) {
    setRetryError(null);
    setRetrying(jobId);
    try {
      await api.retryJob(jobId);
      reload();
    } catch (err) {
      setRetryError(err.message);
    } finally {
      setRetrying(null);
    }
  }

  if (loading && !data) return <Loading />;
  if (error && !data) return <Alert variant="error">{error.message}</Alert>;

  return (
    <div className="stack">
      <div className="page-head">
        <h1>Dashboard</h1>
        <Button to="/recruiter/jobs/new" small>
          New job
        </Button>
      </div>
      <section aria-labelledby="open-jobs-heading">
        <h2 id="open-jobs-heading">Open jobs</h2>
        {data.jobs.length === 0 ? (
          <EmptyState title="No open jobs">Publish a job to see it here.</EmptyState>
        ) : (
          <div className="card-grid">
            {data.jobs.map((job) => (
              <JobCard key={job.id} job={job} />
            ))}
          </div>
        )}
      </section>
      <div className="two-col">
        <Attention
          attention={data.attention}
          isAdmin={user.role === "admin"}
          onRetry={retry}
          retrying={retrying}
          retryError={retryError}
        />
        <QueuePanel queue={data.queue} />
      </div>
    </div>
  );
}
