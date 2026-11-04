import { useState } from "react";
import Alert from "../../../components/Alert.jsx";
import Button from "../../../components/Button.jsx";
import { Loading } from "../../../components/Spinner.jsx";
import { api } from "../../../api.js";
import useLoad from "../../../utils/useLoad.js";

// Who interviews for this job. Only assigned interviewers see the job, and of it only the
// candidates in the interview stages.
export function InterviewersPanel({ jobId, onChange }) {
  const { data, error, loading, reload } = useLoad(() => api.jobInterviewers(jobId), [jobId]);
  const [choice, setChoice] = useState("");
  const [busy, setBusy] = useState(null);
  const [actionError, setActionError] = useState(null);

  async function run(name, fn) {
    setBusy(name);
    setActionError(null);
    try {
      await fn();
      setChoice("");
      reload();
      onChange?.();
    } catch (err) {
      setActionError(err.message);
    } finally {
      setBusy(null);
    }
  }

  if (loading && !data) return <Loading />;
  return (
    <section className="card stack" aria-labelledby="interviewers-heading">
      <h2 id="interviewers-heading">Interviewers</h2>
      <p className="muted">
        Assigned interviewers see this job and its candidates in the interview stages, never their identities.
      </p>
      {error && <Alert variant="error">{error.message}</Alert>}
      {actionError && <Alert variant="error">{actionError}</Alert>}
      {data && (
        <>
          {data.assigned.length === 0 ? (
            <p className="muted">No interviewers assigned yet.</p>
          ) : (
            <ul className="plain-list">
              {data.assigned.map((u) => (
                <li key={u.id} className="row-between">
                  <span>
                    {u.full_name} <span className="muted">{u.email}</span>
                  </span>
                  <Button
                    variant="secondary"
                    small
                    busy={busy === `remove-${u.id}`}
                    aria-label={`Remove ${u.full_name}`}
                    onClick={() => run(`remove-${u.id}`, () => api.removeInterviewer(jobId, u.id))}
                  >
                    Remove
                  </Button>
                </li>
              ))}
            </ul>
          )}
          <div className="btn-row">
            <label>
              <span className="visually-hidden">Interviewer to assign</span>
              <select aria-label="Interviewer to assign" value={choice} onChange={(e) => setChoice(e.target.value)}>
                <option value="">Choose an interviewer…</option>
                {data.available.map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.full_name}
                  </option>
                ))}
              </select>
            </label>
            <Button
              small
              disabled={!choice}
              busy={busy === "assign"}
              onClick={() => run("assign", () => api.assignInterviewer(jobId, Number(choice)))}
            >
              Assign
            </Button>
          </div>
          {data.available.length === 0 && data.assigned.length === 0 && (
            <p className="muted">There are no active interviewer accounts. An admin can add them under Users.</p>
          )}
        </>
      )}
    </section>
  );
}

export default function InterviewsTab({ jobId }) {
  return (
    <div className="stack">
      <InterviewersPanel jobId={jobId} />
    </div>
  );
}
