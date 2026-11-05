import { useState } from "react";
import Alert from "../../../components/Alert.jsx";
import Button from "../../../components/Button.jsx";

export const PURPOSE_TONES = { "verify a claim": "warn", "probe depth": "info", "fill a gap": "danger" };
const PURPOSES = Object.keys(PURPOSE_TONES);

function Question({ q }) {
  return (
    <li className="kit-question">
      <p className="kit-question__text">{q.text}</p>
      <p className="kit-question__meta">
        <span className={`badge badge--${PURPOSE_TONES[q.purpose] ?? "info"}`}>{q.purpose}</span>
        {q.claim_id && (
          <span className="muted">
            {" "}
            Targets claim <code>{q.claim_id}</code>
            {q.claim_text ? `: “${q.claim_text}”` : ""}
          </span>
        )}
        {q.source === "edited" && <span className="badge">edited</span>}
      </p>
      {q.strong_answer && (
        <p className="kit-question__strong">
          <span className="muted">A strong answer shows:</span> {q.strong_answer}
        </p>
      )}
    </li>
  );
}

function KitEditor({ kit, onSave, onCancel }) {
  const [dims, setDims] = useState(() => kit.dimensions.map((d) => ({ ...d, questions: d.questions.map((q) => ({ ...q })) })));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  function update(di, qi, patch) {
    setDims((all) =>
      all.map((d, i) => (i !== di ? d : { ...d, questions: d.questions.map((q, j) => (j === qi ? { ...q, ...patch } : q)) }))
    );
  }
  function add(di) {
    setDims((all) =>
      all.map((d, i) =>
        i !== di ? d : { ...d, questions: [...d.questions, { id: `new-${Date.now()}`, text: "", purpose: "probe depth", strong_answer: "" }] }
      )
    );
  }
  function remove(di, qi) {
    setDims((all) => all.map((d, i) => (i !== di ? d : { ...d, questions: d.questions.filter((_, j) => j !== qi) })));
  }

  async function save() {
    setBusy(true);
    setError(null);
    try {
      await onSave(dims);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="stack kit-editor">
      {dims.map((d, di) => (
        <fieldset key={d.key}>
          <legend>{d.name}</legend>
          {d.questions.map((q, qi) => (
            <div key={q.id} className="kit-editor__q">
              <label>
                Question
                <textarea rows={2} value={q.text} onChange={(e) => update(di, qi, { text: e.target.value })} />
              </label>
              <div className="two-fields">
                <label>
                  Purpose
                  <select value={q.purpose} onChange={(e) => update(di, qi, { purpose: e.target.value })}>
                    {PURPOSES.map((p) => (
                      <option key={p}>{p}</option>
                    ))}
                  </select>
                </label>
                <label>
                  A strong answer shows
                  <input value={q.strong_answer ?? ""} onChange={(e) => update(di, qi, { strong_answer: e.target.value })} />
                </label>
              </div>
              <Button variant="secondary" small onClick={() => remove(di, qi)} aria-label={`Remove question ${qi + 1} of ${d.name}`}>
                Remove
              </Button>
            </div>
          ))}
          <Button variant="secondary" small onClick={() => add(di)}>
            Add a question
          </Button>
        </fieldset>
      ))}
      {error && <Alert variant="error">{error}</Alert>}
      <div className="btn-row">
        <Button busy={busy} onClick={save}>
          Save as a new version
        </Button>
        <Button variant="secondary" onClick={onCancel}>
          Cancel
        </Button>
      </div>
    </div>
  );
}

// The questions of one kit by dimension. `onSave` (given only to those who may edit) turns on
// the editor; saving makes a new version.
export default function KitView({ kit, onSave, showAnchors = false }) {
  const [editing, setEditing] = useState(false);
  if (!kit) return null;
  if (kit.status === "generating")
    return (
      <p className="muted" role="status">
        Preparing the interview kit{kit.job_status === "queued" && kit.queue_position ? ` (queued, position ${kit.queue_position})` : "…"}
      </p>
    );
  if (kit.status === "failed") return <Alert variant="error">The kit could not be made: {kit.error}</Alert>;
  if (editing)
    return (
      <KitEditor
        kit={kit}
        onCancel={() => setEditing(false)}
        onSave={async (dims) => {
          await onSave(dims);
          setEditing(false);
        }}
      />
    );
  const sourceLabel = { llm: "written by the local model", fallback: "template questions", edited: "edited" }[kit.source] ?? kit.source;
  return (
    <div className="stack kit">
      {kit.stale && (
        <Alert variant="warning">
          Kit may be out of date, regenerate. The candidate was assessed or verified again after these questions were
          written.
        </Alert>
      )}
      <p className="muted">
        Version {kit.version} · {sourceLabel}
        {kit.seconds != null && kit.source !== "edited" ? ` · ${kit.seconds} s` : ""}
      </p>
      {kit.dimensions.map((d) => (
        <section key={d.key} className="kit-dim" aria-label={`Questions on ${d.name}`}>
          <h4>{d.name}</h4>
          {showAnchors && d.anchors && (
            <ol className="anchor-list" aria-label={`${d.name} anchors`}>
              {Object.entries(d.anchors).map(([level, text]) => (
                <li key={level}>
                  <strong>{level}</strong> {text}
                </li>
              ))}
            </ol>
          )}
          <ul className="plain-list">
            {d.questions.map((q) => (
              <Question key={q.id} q={q} />
            ))}
          </ul>
        </section>
      ))}
      {kit.notes?.length > 0 && (
        <details>
          <summary>Notes on this kit ({kit.notes.length})</summary>
          <ul>
            {kit.notes.map((n) => (
              <li key={n}>{n}</li>
            ))}
          </ul>
        </details>
      )}
      {onSave && (
        <div>
          <Button variant="secondary" small onClick={() => setEditing(true)}>
            Edit questions
          </Button>
        </div>
      )}
    </div>
  );
}
