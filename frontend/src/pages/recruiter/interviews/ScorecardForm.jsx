import { useEffect, useRef, useState } from "react";
import Alert from "../../../components/Alert.jsx";
import Button from "../../../components/Button.jsx";
import { api } from "../../../api.js";
import { RECOMMENDATION_LABELS } from "../candidate/InterviewsTab.jsx";

export function emptyScorecard(dimensions) {
  return {
    ratings: Object.fromEntries(dimensions.map((d) => [d.key, { level: null, not_assessed: false, notes: "" }])),
    recommendation: null,
    summary: "",
  };
}

export function fromSaved(saved, dimensions) {
  const empty = emptyScorecard(dimensions);
  if (!saved) return empty;
  return {
    ratings: { ...empty.ratings, ...saved.ratings },
    recommendation: saved.recommendation,
    summary: saved.summary ?? "",
  };
}

// What still stops a submission; the server checks the same.
export function missing(card, dimensions) {
  const out = dimensions
    .filter((d) => card.ratings[d.key]?.level == null && !card.ratings[d.key]?.not_assessed)
    .map((d) => d.name);
  if (!card.recommendation) out.push("the overall recommendation");
  return out;
}

function Dimension({ dim, rating, disabled, onChange }) {
  const name = `level-${dim.key}`;
  return (
    <fieldset className="score-dim" disabled={disabled}>
      <legend>{dim.name}</legend>
      {dim.description && <p className="hint">{dim.description}</p>}
      <div className="score-levels" role="radiogroup" aria-label={`${dim.name} level`}>
        {dim.anchors.map((a) => (
          <label key={a.level} className={`score-level ${rating.level === a.level ? "score-level--on" : ""}`.trim()}>
            <input
              type="radio"
              name={name}
              checked={rating.level === a.level}
              onChange={() => onChange({ ...rating, level: a.level, not_assessed: false })}
              aria-label={`${dim.name} level ${a.level}`}
            />
            <strong>{a.level}</strong> <span>{a.description}</span>
          </label>
        ))}
        <label className={`score-level ${rating.not_assessed ? "score-level--on" : ""}`.trim()}>
          <input
            type="radio"
            name={name}
            checked={Boolean(rating.not_assessed)}
            onChange={() => onChange({ ...rating, level: null, not_assessed: true })}
            aria-label={`${dim.name} not assessed`}
          />
          <span>Not assessed in this interview</span>
        </label>
      </div>
      <label>
        Notes on {dim.name}
        <textarea rows={2} value={rating.notes ?? ""} onChange={(e) => onChange({ ...rating, notes: e.target.value })} />
      </label>
    </fieldset>
  );
}

// The scorecard: levels against the anchors, notes, a recommendation and a summary. Drafts save on
// their own; submitting locks it. A bias-check warning asks for a revision but does not block.
export default function ScorecardForm({ bookingId, dimensions, saved, kitId, onSubmitted, autosaveDelay = 800 }) {
  const [card, setCard] = useState(() => fromSaved(saved, dimensions));
  const [status, setStatus] = useState(saved ? "Saved" : "");
  const [error, setError] = useState(null);
  const [warning, setWarning] = useState(null);
  const [busy, setBusy] = useState(false);
  const locked = saved?.status === "submitted";
  const dirty = useRef(false);
  const latest = useRef(card);
  latest.current = card;

  useEffect(() => {
    if (!dirty.current || locked) return undefined;
    setStatus("Unsaved changes");
    const timer = setTimeout(async () => {
      try {
        await api.saveScorecard(bookingId, latest.current);
        dirty.current = false;
        setStatus("Saved");
      } catch (err) {
        setStatus("");
        setError(err.message);
      }
    }, autosaveDelay);
    return () => clearTimeout(timer);
  }, [card, bookingId, autosaveDelay, locked]);

  function change(patch) {
    dirty.current = true;
    setWarning(null);
    setCard((c) => ({ ...c, ...patch }));
  }

  async function submit(confirm) {
    setBusy(true);
    setError(null);
    try {
      await api.saveScorecard(bookingId, latest.current);
      dirty.current = false;
      const out = await api.submitScorecard(bookingId, { confirm, kitId });
      if (!out.submitted) {
        setWarning(out);
      } else {
        setWarning(null);
        onSubmitted?.(out);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  const left = missing(card, dimensions);
  return (
    <form className="stack scorecard" aria-label="Scorecard" onSubmit={(e) => e.preventDefault()}>
      <div className="row-between">
        <h2>Your scorecard</h2>
        <span className="muted" role="status" aria-live="polite" aria-label="Save status">
          {locked ? "Submitted and locked" : status}
        </span>
      </div>
      {locked && saved.unlock_reason == null && (
        <Alert variant="info">Submitted. Only an admin can unlock it.</Alert>
      )}
      {saved?.unlock_reason && !locked && (
        <Alert variant="info">
          Unlocked by {saved.unlocked_by}: {saved.unlock_reason}
        </Alert>
      )}
      {dimensions.map((dim) => (
        <Dimension
          key={dim.key}
          dim={dim}
          disabled={locked}
          rating={card.ratings[dim.key]}
          onChange={(rating) => change({ ratings: { ...card.ratings, [dim.key]: rating } })}
        />
      ))}
      <fieldset disabled={locked}>
        <legend>Overall recommendation</legend>
        <div className="btn-row">
          {Object.entries(RECOMMENDATION_LABELS).map(([value, label]) => (
            <label key={value} className={`score-level ${card.recommendation === value ? "score-level--on" : ""}`.trim()}>
              <input type="radio" name="recommendation" checked={card.recommendation === value} onChange={() => change({ recommendation: value })} />
              {label}
            </label>
          ))}
        </div>
      </fieldset>
      <label>
        Summary
        <textarea rows={4} disabled={locked} value={card.summary} onChange={(e) => change({ summary: e.target.value })} />
      </label>
      {warning && (
        <Alert variant="warning">
          <p>{warning.message}</p>
          <ul>
            {warning.warnings.map((w) => (
              <li key={`${w.where}-${w.term}`}>
                {w.where}: “{w.term}” ({w.kind})
              </li>
            ))}
          </ul>
        </Alert>
      )}
      {error && <Alert variant="error">{error}</Alert>}
      {!locked && (
        <div className="btn-row">
          {warning ? (
            <Button variant="secondary" busy={busy} onClick={() => submit(true)}>
              Submit anyway
            </Button>
          ) : (
            <Button busy={busy} disabled={left.length > 0} onClick={() => submit(false)}>
              Submit scorecard
            </Button>
          )}
          {left.length > 0 && <span className="muted">Still needed: {left.join(", ")}</span>}
        </div>
      )}
    </form>
  );
}
