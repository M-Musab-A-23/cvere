import { useEffect, useId, useState } from "react";
import Alert from "../../../components/Alert.jsx";
import Button from "../../../components/Button.jsx";
import Field from "../../../components/Field.jsx";
import { disagreeingItems, reasonProblem } from "./helpers.js";

const VERBS = {
  shortlist: ["Shortlist", "Shortlisting"],
  reject: ["Reject", "Rejecting"],
  undo: ["Undo shortlist for", "Undoing the shortlist for"],
  undo_reject: ["Undo rejection for", "Undoing the rejection for"],
};

// Asks who is deciding. A written reason is asked for only when the decision goes against the
// system's suggestion.
export default function DecisionModal({ decision, items, busy, error, decidedBy, onDecidedBy, onCancel, onConfirm }) {
  const headingId = useId();
  const [reason, setReason] = useState("");
  const [touched, setTouched] = useState(false);
  const disagreeing = disagreeingItems(items, decision);
  const needsReason = disagreeing.length > 0;
  const problem = needsReason ? reasonProblem(reason) : null;
  const ready = decidedBy.trim().length > 0 && !problem;

  useEffect(() => {
    const onKey = (event) => event.key === "Escape" && !busy && onCancel();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [busy, onCancel]);

  function submit(event) {
    event.preventDefault();
    setTouched(true);
    if (ready) onConfirm(decidedBy.trim(), needsReason ? reason.trim() : undefined);
  }

  const [verb] = VERBS[decision];
  return (
    <div className="modal-backdrop">
      <form className="modal card" role="dialog" aria-modal="true" aria-labelledby={headingId} onSubmit={submit} noValidate>
        <h2 id={headingId}>
          {verb} {items.length} {items.length === 1 ? "candidate" : "candidates"}
        </h2>
        <p className="muted">{items.map((i) => i.label).join(", ")}</p>
        {error && <Alert variant="error">{error}</Alert>}
        <Field
          label="Decided by"
          required
          value={decidedBy}
          onChange={(e) => onDecidedBy(e.target.value)}
          maxLength={200}
          autoComplete="name"
          autoFocus
          error={touched && !decidedBy.trim() ? "Say who is making this decision." : undefined}
        />
        {needsReason && (
          <>
            <Alert variant="warning">
              {decision === "undo_reject" ? (
                "Reopening a rejected candidate needs a reason. The candidate will be shown as under review again."
              ) : (
                <>
                  {decision === "shortlist" ? "The system did not suggest " : "The system suggested shortlisting "}
                  {disagreeing.map((i) => i.label).join(", ")}. This decision goes against that, so it needs a reason.
                </>
              )}
            </Alert>
            <Field
              as="textarea"
              label="Reason"
              required
              hint="Recorded with the decision. At least 10 characters."
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              rows={3}
              maxLength={2000}
              error={touched ? problem : undefined}
            />
          </>
        )}
        <div className="btn-row">
          <Button type="submit" busy={busy} disabled={touched && !ready}>
            Confirm
          </Button>
          <Button variant="secondary" onClick={onCancel} disabled={busy}>
            Cancel
          </Button>
        </div>
      </form>
    </div>
  );
}
