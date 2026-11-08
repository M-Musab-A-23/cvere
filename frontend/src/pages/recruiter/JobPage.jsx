import { useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { Icon } from "../../components/ui/Icon.tsx";
import Alert from "../../components/Alert.jsx";
import Button from "../../components/Button.jsx";
import { Loading } from "../../components/Spinner.jsx";
import StatusBadge from "../../components/StatusBadge.jsx";
import { api } from "../../api.js";
import { useAuth } from "../../auth/AuthContext.jsx";
import { EMPLOYMENT_TYPES, formatDate } from "../../utils/format.js";
import useLoad from "../../utils/useLoad.js";
import ApplicationsList from "./ApplicationsList.jsx";
import JobForm from "./JobForm.jsx";
import InterviewsTab from "./interviews/InterviewsTab.jsx";
import RankingTab from "./ranking/RankingTab.jsx";
import RubricPanel from "./RubricPanel.jsx";

const STAFF_TABS = [
  ["overview", "Job and rubric"],
  ["applications", "Applications"],
  ["ranking", "Ranking"],
  ["interviews", "Interviews"],
];
// Interviewers see the candidates of a job in the interview stages, nothing of the rubric or the
// ranking.
const INTERVIEWER_TABS = [["applications", "Applications"]];

export default function JobPage() {
  const auth = useAuth();
  const staff = ["admin", "recruiter"].includes(auth.user.role);
  const TABS = staff ? STAFF_TABS : INTERVIEWER_TABS;
  const { jobId } = useParams();
  const { data: job, error, loading, reload } = useLoad(() => api.job(jobId), [jobId]);
  const [editing, setEditing] = useState(false);
  const [actionError, setActionError] = useState(null);
  const [busy, setBusy] = useState(null);
  const [versions, setVersions] = useState([]);
  const [params, setParams] = useSearchParams();
  const tab = TABS.some(([id]) => id === params.get("tab")) ? params.get("tab") : TABS[0][0];

  const hasApproved = versions.some((v) => v.status === "approved");

  async function run(name, fn) {
    setActionError(null);
    setBusy(name);
    try {
      await fn();
      reload();
    } catch (err) {
      setActionError(err.message);
    } finally {
      setBusy(null);
    }
  }

  if (loading && !job) return <Loading />;
  if (error && !job) return <Alert variant="error">{error.message}</Alert>;

  return (
    <div className="stack">
      <p>
        <Link to="/recruiter/jobs" className="link-icon">
          <Icon name="arrow-left" />
          All jobs
        </Link>
      </p>
      <div className="page-head">
        <h1>{job.title}</h1>
        <div className="btn-row">
          <StatusBadge status={job.status} />
          {staff && (
            <Button to={`/recruiter/jobs/${job.id}/board`} variant="secondary">
              Pipeline board
            </Button>
          )}
          {staff && job.status === "draft" && (
            <Button
              onClick={() => run("publish", () => api.publishJob(job.id))}
              busy={busy === "publish"}
              disabled={!hasApproved}
              title={hasApproved ? undefined : "Approve a rubric first"}
            >
              Publish
            </Button>
          )}
          {staff && job.status === "open" && (
            <Button variant="danger" onClick={() => run("close", () => api.closeJob(job.id))} busy={busy === "close"}>
              Close job
            </Button>
          )}
        </div>
      </div>
      {actionError && <Alert variant="error">{actionError}</Alert>}
      {job.status === "draft" && !hasApproved && (
        <Alert variant="info">Approve a rubric to enable publishing.</Alert>
      )}

      <div className="tabs" role="tablist" aria-label="Job sections">
        {TABS.map(([id, label]) => (
          <button
            key={id}
            type="button"
            role="tab"
            aria-selected={tab === id}
            className={`tab ${tab === id ? "tab--on" : ""}`.trim()}
            onClick={() => setParams(id === TABS[0][0] ? {} : { tab: id }, { replace: true })}
          >
            {label}
          </button>
        ))}
      </div>

      {tab === "overview" && (
        <>
      <section className="card" aria-labelledby="details-heading">
        <div className="page-head">
          <h2 id="details-heading">Details</h2>
          {job.status === "draft" && !editing && (
            <Button variant="secondary" small onClick={() => setEditing(true)}>
              Edit
            </Button>
          )}
        </div>
        {editing ? (
          <JobForm
            job={job}
            submitLabel="Save changes"
            onCancel={() => setEditing(false)}
            onSubmit={async (payload) => {
              setActionError(null);
              try {
                await api.updateJob(job.id, payload);
                setEditing(false);
                reload();
              } catch (err) {
                setActionError(err.message);
              }
            }}
          />
        ) : (
          <>
            <ul className="meta">
              {job.department && <li>{job.department}</li>}
              {job.location && <li>{job.location}</li>}
              <li>{EMPLOYMENT_TYPES[job.employment_type] ?? job.employment_type}</li>
              {job.closes_at && <li>Closes {formatDate(job.closes_at)}</li>}
              {job.published_at && <li>Published {formatDate(job.published_at)}</li>}
            </ul>
            <div className="prose">{job.description}</div>
            {job.status === "open" && (
              <p>
                <Link to={`/careers/${job.id}`}>View public posting</Link>
              </p>
            )}
          </>
        )}
      </section>

      <RubricPanel jobId={job.id} jobStatus={job.status} onVersions={setVersions} />
        </>
      )}
      {tab === "applications" && <ApplicationsList jobId={job.id} />}
      {tab === "ranking" && <RankingTab jobId={job.id} />}
      {tab === "interviews" && <InterviewsTab jobId={job.id} />}
    </div>
  );
}
