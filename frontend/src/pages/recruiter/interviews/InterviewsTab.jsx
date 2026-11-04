import { useState } from "react";
import Alert from "../../../components/Alert.jsx";
import Button from "../../../components/Button.jsx";
import { Loading } from "../../../components/Spinner.jsx";
import { api } from "../../../api.js";
import useLoad from "../../../utils/useLoad.js";
import StageEditor, { emptyStage } from "./StageEditor.jsx";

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

// The job's interview plan: stages in order, each with its dimensions and interviewers.
export function PlanPanel({ jobId, version }) {
  const { data, error, loading, reload } = useLoad(
    () => Promise.all([api.interviewPlan(jobId), api.jobInterviewers(jobId)]),
    [jobId, version]
  );
  const [editing, setEditing] = useState(null); // "new" or a stage id
  const [actionError, setActionError] = useState(null);

  if (loading && !data) return <Loading />;
  if (error && !data) return <Alert variant="error">{error.message}</Alert>;
  const [plan, people] = data;
  const names = Object.fromEntries(plan.dimensions.map((d) => [d.key, d.name]));

  async function save(stage, id) {
    if (id) await api.updateStage(id, stage);
    else await api.createStage(jobId, stage);
    setEditing(null);
    reload();
  }

  async function remove(stage) {
    setActionError(null);
    try {
      await api.deleteStage(stage.id);
      reload();
    } catch (err) {
      setActionError(err.message);
    }
  }

  const editorProps = {
    dimensions: plan.dimensions,
    interviewers: people.assigned,
    durationRange: plan.duration_range,
    onCancel: () => setEditing(null),
  };

  return (
    <section className="card stack" aria-labelledby="plan-heading">
      <div className="page-head">
        <h2 id="plan-heading">Interview plan</h2>
        {editing === null && plan.dimensions.length > 0 && (
          <Button small onClick={() => setEditing("new")}>
            Add stage
          </Button>
        )}
      </div>
      {plan.dimensions.length === 0 && <Alert variant="info">Approve a rubric before planning interviews.</Alert>}
      {actionError && <Alert variant="error">{actionError}</Alert>}
      {plan.stages.length === 0 && editing === null && plan.dimensions.length > 0 && (
        <p className="muted">No stages yet. Add one for each interview a candidate goes through.</p>
      )}
      <ol className="plain-list stage-list">
        {plan.stages.map((stage) =>
          editing === stage.id ? (
            <li key={stage.id}>
              <StageEditor
                {...editorProps}
                initial={{
                  name: stage.name,
                  position: stage.position,
                  duration_minutes: stage.duration_minutes,
                  dimension_keys: stage.dimension_keys,
                  interviewer_ids: stage.interviewers.map((u) => u.id),
                }}
                onSave={(s) => save(s, stage.id)}
              />
            </li>
          ) : (
            <li key={stage.id} className="stage-row">
              <div className="row-between">
                <h3>
                  {stage.position}. {stage.name} <span className="muted">· {stage.duration_minutes} min</span>
                </h3>
                {editing === null && (
                  <div className="btn-row">
                    <Button variant="secondary" small onClick={() => setEditing(stage.id)} aria-label={`Edit ${stage.name}`}>
                      Edit
                    </Button>
                    <Button variant="danger" small onClick={() => remove(stage)} aria-label={`Delete ${stage.name}`}>
                      Delete
                    </Button>
                  </div>
                )}
              </div>
              <p>
                <span className="muted">Covers:</span> {stage.dimension_keys.map((k) => names[k] ?? k).join(", ")}
              </p>
              <p>
                <span className="muted">Interviewers:</span> {stage.interviewers.map((u) => u.full_name).join(", ")}
              </p>
            </li>
          )
        )}
      </ol>
      {editing === "new" && <StageEditor {...editorProps} initial={emptyStage(plan.dimensions)} onSave={(s) => save(s)} />}
    </section>
  );
}

export default function InterviewsTab({ jobId }) {
  const [version, setVersion] = useState(0);
  return (
    <div className="stack">
      <PlanPanel jobId={jobId} version={version} />
      <InterviewersPanel jobId={jobId} onChange={() => setVersion((v) => v + 1)} />
    </div>
  );
}
