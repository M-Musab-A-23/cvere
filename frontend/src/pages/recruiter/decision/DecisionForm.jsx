import { useState } from "react";
import Alert from "../../../components/Alert.jsx";
import Button from "../../../components/Button.jsx";
import Field from "../../../components/Field.jsx";
import { MIN_REASON, OUTCOME_LABELS, againstPanel, reasonProblem } from "./helpers.js";

// The decision on an interviewed candidate. A decision against what most interviewers recommended
// shows a warning, needs a confirmation and a reason that says so.
export default function DecisionForm({ packet, onDecide }) {
  const [outcome, setOutcome] = useState("");
  const [reason, setReason] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [touched, setTouched] = useState(false);

  const majority = packet.panel_majority;
  const against = againstPanel(outcome, majority);
  const problem = outcome ? reasonProblem(outcome, reason, majority) : null;

  async function submit(event) {
    event.preventDefault();
    setTouched(true);
    if (!outcome || problem || (against && !confirmed)) return;
    setBusy(true);
    setError(null);
    try {
      await onDecide({ outcome, reason: reason.trim(), confirmAgainstPanel: against && confirmed });
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="stack" onSubmit={submit} aria-label="Decision">
      <fieldset>
        <legend>Decision</legend>
        <div className="radio-row">
          {Object.entries(OUTCOME_LABELS).map(([value, text]) => (
            <label key={value}>
              <input
                type="radio"
                name="outcome"
                value={value}
                checked={outcome === value}
                onChange={() => {
                  setOutcome(value);
                  setConfirmed(false);
                }}
              />{" "}
              {text}
            </label>
          ))}
        </div>
        {outcome === "offer" && (
          <p className="muted">An offer needs the approval of an admin other than you before it is made.</p>
        )}
      </fieldset>
      {against && (
        <Alert variant="warning" title="This goes against the panel">
          Most interviewers recommended <strong>{majority}</strong>, and this decision is the opposite. Say so in your reason
          (for example, &ldquo;Against the panel: &hellip;&rdquo;). It will be flagged in the audit log and on the dashboard.
          <label className="check-line">
            <input type="checkbox" checked={confirmed} onChange={(e) => setConfirmed(e.target.checked)} /> I understand and
            confirm this decision.
          </label>
        </Alert>
      )}
      <Field
        label="Reason"
        as="textarea"
        rows={3}
        required
        value={reason}
        onChange={(e) => setReason(e.target.value)}
        hint={`At least ${MIN_REASON} characters. Kept with the decision and shown to the approver.`}
        error={touched ? problem : undefined}
      />
      {touched && against && !confirmed && <p className="field-error">Confirm that you are going against the panel.</p>}
      {error && <Alert variant="error">{error}</Alert>}
      <div>
        <Button type="submit" busy={busy} disabled={!outcome}>
          {outcome === "offer" ? "Propose the offer" : outcome === "reject" ? "Reject the candidate" : outcome === "hold" ? "Put on hold" : "Record the decision"}
        </Button>
      </div>
    </form>
  );
}
