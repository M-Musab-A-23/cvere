import { useState } from "react";
import { Button, Callout, SectionCard, Textarea } from "../../components/ui";
import { api } from "../../api.js";
import type { StatusFeedback, StatusReview } from "../../types/api";
import { formatDate } from "../../utils/format.js";

function Points({ title, items }: { title: string; items: string[] }) {
  if (items.length === 0) return null;
  return (
    <div className="flex flex-col gap-2">
      <h3 className="text-label-m text-ink">{title}</h3>
      <ul className="m-0 flex list-disc flex-col gap-1 pl-5 text-body-s text-ink-secondary">
        {items.map((t) => (
          <li key={t}>{t}</li>
        ))}
      </ul>
    </div>
  );
}

// Feedback a recruiter approved for a candidate who was not selected.
export function FeedbackCard({ feedback }: { feedback: StatusFeedback | null }) {
  if (!feedback) return null;
  return (
    <SectionCard title="Feedback on your application" icon="message">
      <Points title="What went well" items={feedback.strengths} />
      <Points title="What we would have liked to see more of" items={feedback.development} />
    </SectionCard>
  );
}

type ReviewProps = { token: string; review: StatusReview | null; onChanged: () => void };

// "Ask for a human review of this decision": once, with an optional message; then the answer.
export function ReviewCard({ token, review, onChanged }: ReviewProps) {
  const [open, setOpen] = useState(false);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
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
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  if (review.status === "resolved")
    return (
      <SectionCard title="Human review" icon="scale">
        <p className="text-body-s text-ink-secondary">
          A person reviewed the decision{review.requested_at ? ` you asked about on ${formatDate(review.requested_at)}` : ""}.{" "}
          {review.outcome === "changed" ? "The decision is being looked at again." : "The decision stands."}
        </p>
        <blockquote className="m-0 border-l-2 border-accent pl-4 text-body-s text-ink">{review.response}</blockquote>
      </SectionCard>
    );
  if (review.status === "open")
    return (
      <SectionCard title="Human review" icon="scale">
        <p className="text-body-s text-ink-secondary">
          We received your request on {formatDate(review.requested_at)}. A person will review the decision and answer you here.
        </p>
      </SectionCard>
    );
  if (!review.can_request) return null;
  return (
    <SectionCard title="Human review" icon="scale">
      {!open ? (
        <>
          <p className="text-body-s text-ink-secondary">If you would like a person to look at this decision again, you can ask once.</p>
          <div>
            <Button variant="secondary" onClick={() => setOpen(true)}>
              Ask for a human review of this decision
            </Button>
          </div>
        </>
      ) : (
        <div className="flex flex-col gap-3">
          <Textarea
            label="Anything you would like the reviewer to know (optional)"
            rows={4}
            maxLength={max}
            value={message}
            onChange={(e) => setMessage(e.target.value)}
          />
          <p className="text-label-s text-ink-muted" aria-live="polite">
            {message.length} of {max} characters
          </p>
          {error && (
            <Callout tone="danger" title="We could not send your request" role="alert">
              {error}
            </Callout>
          )}
          <div className="flex flex-wrap gap-3">
            <Button loading={busy} onClick={send}>
              Send my request
            </Button>
            <Button variant="ghost" onClick={() => setOpen(false)}>
              Cancel
            </Button>
          </div>
        </div>
      )}
    </SectionCard>
  );
}
