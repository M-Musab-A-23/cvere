import { useState } from "react";
import { Button, Callout, SectionCard, Select } from "../../components/ui";
import { api } from "../../api.js";
import type { StatusOffer } from "../../types/api";
import { formatDate, formatDateTime } from "../../utils/format.js";

function Term({ label, children }: { label: string; children: string }) {
  return (
    <div className="flex flex-col gap-[2px]">
      <dt className="text-label-s text-ink-muted">{label}</dt>
      <dd className="m-0 text-label-m text-ink">{children}</dd>
    </div>
  );
}

function Terms({ offer }: { offer: StatusOffer }) {
  return (
    <dl className="m-0 grid gap-4 sm:grid-cols-2">
      <Term label="Position">{offer.job_title}</Term>
      <Term label="Start date">{formatDate(offer.start_date)}</Term>
      <Term label="Employment type">{offer.employment_type}</Term>
      {offer.location && <Term label="Location">{offer.location}</Term>}
      {offer.compensation_text && <Term label="Compensation">{offer.compensation_text}</Term>}
      <Term label="Please reply by">{formatDateTime(offer.response_deadline)}</Term>
    </dl>
  );
}

type Props = { token: string; offer: StatusOffer | null; onChanged: () => void };

// The candidate's offer: its terms, the letter, and accept or decline (each with a confirmation).
export default function OfferCard({ token, offer, onChanged }: Props) {
  const [asking, setAsking] = useState<"accept" | "decline" | null>(null);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function answer() {
    setBusy(true);
    setError(null);
    try {
      if (asking === "accept") await api.acceptOffer(token);
      else await api.declineOffer(token, reason);
      setAsking(null);
      onChanged();
    } catch (err) {
      setError((err as Error).message);
      onChanged();
    } finally {
      setBusy(false);
    }
  }

  if (!offer)
    return (
      <SectionCard tone="light" title="Your offer">
        <p className="text-body-m text-ink-secondary">
          We are pleased to offer you the position. The details of your offer will appear here shortly.
        </p>
      </SectionCard>
    );

  return (
    <SectionCard tone="light" title="Your offer">
      {offer.status === "sent" && <p className="text-body-m text-ink-secondary">We are pleased to offer you the position below.</p>}
      {offer.status === "accepted" && (
        <Callout
          tone="success"
          role="status"
          title={`You accepted this offer on ${formatDate(offer.responded_at)}. We will be in touch about the next steps.`}
        />
      )}
      {offer.status === "declined" && (
        <Callout
          tone="info"
          role="status"
          title={`You declined this offer on ${formatDate(offer.responded_at)}. Thank you for letting us know.`}
        />
      )}
      {offer.status === "expired" && (
        <Callout
          tone="warning"
          role="status"
          title="This offer expired because it was not answered by the deadline. Please contact us if you are still interested."
        />
      )}
      {offer.status === "withdrawn" && (
        <Callout tone="warning" role="status" title="This offer has been withdrawn. We will contact you." />
      )}
      {offer.status !== "withdrawn" && offer.status !== "expired" && <Terms offer={offer} />}
      {offer.letter_url && (
        <p>
          <a
            href={offer.letter_url}
            download
            className="focus-ring rounded-sm text-label-m text-accent hover:text-accent-hover"
          >
            Download your offer letter (PDF)
          </a>
        </p>
      )}
      {offer.can_respond && !asking && (
        <div className="flex flex-wrap gap-3">
          <Button onClick={() => setAsking("accept")}>Accept the offer</Button>
          <Button variant="secondary" onClick={() => setAsking("decline")}>
            Decline the offer
          </Button>
        </div>
      )}
      {asking && (
        <div
          role="group"
          aria-label={asking === "accept" ? "Confirm acceptance" : "Confirm declining"}
          className="flex flex-col gap-4 rounded-lg border border-line-subtle p-4"
        >
          {asking === "accept" ? (
            <p className="text-body-s text-ink">
              <strong>Accept this offer?</strong> This tells us you will take the position and cannot be undone here.
            </p>
          ) : (
            <>
              <p className="text-body-s text-ink">
                <strong>Decline this offer?</strong> This cannot be undone here.
              </p>
              <Select
                label="Reason (optional)"
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                options={[{ value: "", label: "Choose a reason" }, ...offer.decline_reasons.map((r) => ({ value: r, label: r }))]}
              />
            </>
          )}
          {error && (
            <Callout tone="danger" title="That did not work" role="alert">
              {error}
            </Callout>
          )}
          <div className="flex flex-wrap gap-3">
            <Button loading={busy} variant={asking === "accept" ? "primary" : "danger"} onClick={answer}>
              {asking === "accept" ? "Yes, accept" : "Yes, decline"}
            </Button>
            <Button variant="secondary" onClick={() => setAsking(null)}>
              Go back
            </Button>
          </div>
        </div>
      )}
      {!asking && error && (
        <Callout tone="danger" title="That did not work" role="alert">
          {error}
        </Callout>
      )}
    </SectionCard>
  );
}
