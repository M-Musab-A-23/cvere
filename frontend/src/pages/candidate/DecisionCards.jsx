import { useState } from "react";
import Alert from "../../components/Alert.jsx";
import Button from "../../components/Button.jsx";
import { api } from "../../api.js";
import { formatDate } from "../../utils/format.js";

// Feedback a recruiter approved for a candidate who was not selected.
export function FeedbackCard({ feedback }) {
  if (!feedback) return null;
  return (
    <section className="card stack" aria-label="Feedback on your application">
      <h2>Feedback on your application</h2>
      {feedback.strengths.length > 0 && (
        <div>
          <h3>What went well</h3>
          <ul>
            {feedback.strengths.map((t) => (
              <li key={t}>{t}</li>
            ))}
          </ul>
        </div>
      )}
      {feedback.development.length > 0 && (
        <div>
          <h3>What we would have liked to see more of</h3>
          <ul>
            {feedback.development.map((t) => (
              <li key={t}>{t}</li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}

// "Ask for a human review of this decision": once, with an optional message; then the answer.
export function ReviewCard({ token, review, onChanged }) {
  const [open, setOpen] = useState(false);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  if (!review) return null;
  const max = review.max_message ?? 1000;

  async function send() {
    setBusy(true);
    setError(null);
    try {
      await api.requestReview(token, message.trim());
      setOpen(false);
      onChanged();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  if (review.status === "resolved")
    return (
      <section className="card stack" aria-label="Human review">
        <h2>Human review</h2>
        <p>
          A person reviewed the decision{review.requested_at ? ` you asked about on ${formatDate(review.requested_at)}` : ""}.{" "}
          {review.outcome === "changed" ? "The decision is being looked at again." : "The decision stands."}
        </p>
        <blockquote>{review.response}</blockquote>
      </section>
    );
  if (review.status === "open")
    return (
      <section className="card" aria-label="Human review">
        <h2>Human review</h2>
        <p>
          We received your request on {formatDate(review.requested_at)}. A person will review the decision and answer you here.
        </p>
      </section>
    );
  if (!review.can_request) return null;
  return (
    <section className="card stack" aria-label="Human review">
      <h2>Human review</h2>
      {!open ? (
        <>
          <p>If you would like a person to look at this decision again, you can ask once.</p>
          <div>
            <Button variant="secondary" onClick={() => setOpen(true)}>
              Ask for a human review of this decision
            </Button>
          </div>
        </>
      ) : (
        <div className="stack">
          <label>
            Anything you would like the reviewer to know (optional)
            <textarea rows={4} maxLength={max} value={message} onChange={(e) => setMessage(e.target.value)} />
          </label>
          <p className="muted" aria-live="polite">
            {message.length} of {max} characters
          </p>
          {error && <Alert variant="error">{error}</Alert>}
          <div className="btn-row">
            <Button busy={busy} onClick={send}>
              Send my request
            </Button>
            <Button variant="secondary" onClick={() => setOpen(false)}>
              Cancel
            </Button>
          </div>
        </div>
      )}
    </section>
  );
}
