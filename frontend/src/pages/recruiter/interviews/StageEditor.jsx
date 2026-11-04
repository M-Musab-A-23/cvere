import { useState } from "react";
import Alert from "../../../components/Alert.jsx";
import Button from "../../../components/Button.jsx";
import Field from "../../../components/Field.jsx";

// A new stage starts with the dimensions whose evidence comes from interviews.
export function emptyStage(dimensions) {
  return {
    name: "",
    duration_minutes: 60,
    dimension_keys: dimensions.filter((d) => d.interview).map((d) => d.key),
    interviewer_ids: [],
  };
}

// Why the stage cannot be saved yet, or null. The server checks the same rules.
export function stageProblem(stage, [min, max] = [15, 180]) {
  if (!stage.name.trim()) return "Give the stage a name.";
  const minutes = Number(stage.duration_minutes);
  if (!Number.isInteger(minutes) || minutes < min || minutes > max)
    return `The duration must be ${min} to ${max} minutes.`;
  if (stage.dimension_keys.length === 0) return "Choose at least one dimension.";
  if (stage.interviewer_ids.length === 0) return "Choose at least one interviewer.";
  return null;
}

function toggle(list, value) {
  return list.includes(value) ? list.filter((v) => v !== value) : [...list, value];
}

export default function StageEditor({ initial, dimensions, interviewers, durationRange, onSave, onCancel }) {
  const [stage, setStage] = useState(initial);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [tried, setTried] = useState(false);
  const problem = stageProblem(stage, durationRange);

  async function submit(event) {
    event.preventDefault();
    setTried(true);
    if (problem) return;
    setBusy(true);
    setError(null);
    try {
      await onSave({ ...stage, name: stage.name.trim(), duration_minutes: Number(stage.duration_minutes) });
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="card stack stage-editor" onSubmit={submit} aria-label="Interview stage">
      <div className="two-fields">
        <Field label="Stage name" value={stage.name} onChange={(e) => setStage({ ...stage, name: e.target.value })} placeholder="Technical" maxLength={100} required />
        <Field
          label="Duration (minutes)"
          type="number"
          min={durationRange[0]}
          max={durationRange[1]}
          step={5}
          value={stage.duration_minutes}
          onChange={(e) => setStage({ ...stage, duration_minutes: e.target.value })}
          required
        />
      </div>
      <fieldset>
        <legend>Rubric dimensions this stage covers</legend>
        <p className="hint">Dimensions marked "interview evidence" are chosen to start with.</p>
        {dimensions.map((d) => (
          <label key={d.key} className="check-inline stage-editor__option">
            <input
              type="checkbox"
              checked={stage.dimension_keys.includes(d.key)}
              onChange={() => setStage({ ...stage, dimension_keys: toggle(stage.dimension_keys, d.key) })}
            />{" "}
            {d.name}
            {d.interview && <span className="badge badge--info">interview evidence</span>}
            {d.must_have && <span className="badge">must-have</span>}
          </label>
        ))}
      </fieldset>
      <fieldset>
        <legend>Interviewers on this stage</legend>
        {interviewers.length === 0 ? (
          <p className="muted">Assign interviewers to the job first.</p>
        ) : (
          interviewers.map((u) => (
            <label key={u.id} className="check-inline stage-editor__option">
              <input
                type="checkbox"
                checked={stage.interviewer_ids.includes(u.id)}
                onChange={() => setStage({ ...stage, interviewer_ids: toggle(stage.interviewer_ids, u.id) })}
              />{" "}
              {u.full_name}
            </label>
          ))
        )}
      </fieldset>
      {tried && problem && <Alert variant="error">{problem}</Alert>}
      {error && <Alert variant="error">{error}</Alert>}
      <div className="btn-row">
        <Button type="submit" busy={busy}>
          Save stage
        </Button>
        <Button variant="secondary" onClick={onCancel}>
          Cancel
        </Button>
      </div>
    </form>
  );
}
