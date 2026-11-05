import { useState } from "react";
import Alert from "../../components/Alert.jsx";
import Button from "../../components/Button.jsx";
import { api } from "../../api.js";
import { formatDate, formatDateTime } from "../../utils/format.js";

const NO_REASON = "";

function Terms({ offer }) {
  return (
    <dl className="offer-terms">
      <div>
        <dt>Position</dt>
        <dd>{offer.job_title}</dd>
      </div>
      <div>
        <dt>Start date</dt>
        <dd>{formatDate(offer.start_date)}</dd>
      </div>
      <div>
        <dt>Employment type</dt>
        <dd>{offer.employment_type}</dd>
      </div>
      {offer.location && (
        <div>
          <dt>Location</dt>
          <dd>{offer.location}</dd>
        </div>
      )}
      {offer.compensation_text && (
        <div>
          <dt>Compensation</dt>
          <dd>{offer.compensation_text}</dd>
        </div>
      )}
      <div>
        <dt>Please reply by</dt>
        <dd>{formatDateTime(offer.response_deadline)}</dd>
      </div>
    </dl>
  );
}

// The candidate's offer: its terms, the letter, and accept or decline (each with a confirmation).
export default function OfferCard({ token, offer, onChanged }) {
  const [asking, setAsking] = useState(null); // "accept" | "decline"
  const [reason, setReason] = useState(NO_REASON);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  async function answer() {
    setBusy(true);
    setError(null);
    try {
      if (asking === "accept") await api.acceptOffer(token);
      else await api.declineOffer(token, reason);
      setAsking(null);
      onChanged();
    } catch (err) {
      setError(err.message);
      onChanged();
    } finally {
      setBusy(false);
    }
  }

  if (!offer)
    return (
      <section className="card" aria-label="Your offer">
        <h2>Your offer</h2>
        <p>We are pleased to offer you the position. The details of your offer will appear here shortly.</p>
      </section>
    );

  return (
    <section className="card stack" aria-label="Your offer">
      <h2>Your offer</h2>
      {offer.status === "sent" && <p>We are pleased to offer you the position below.</p>}
      {offer.status === "accepted" && (
        <Alert variant="success">You accepted this offer on {formatDate(offer.responded_at)}. We will be in touch about the next steps.</Alert>
      )}
      {offer.status === "declined" && (
        <Alert variant="info">You declined this offer on {formatDate(offer.responded_at)}. Thank you for letting us know.</Alert>
      )}
      {offer.status === "expired" && (
        <Alert variant="warning">This offer expired because it was not answered by the deadline. Please contact us if you are still interested.</Alert>
      )}
      {offer.status === "withdrawn" && <Alert variant="warning">This offer has been withdrawn. We will contact you.</Alert>}
      {offer.status !== "withdrawn" && offer.status !== "expired" && <Terms offer={offer} />}
      {offer.letter_url && (
        <p>
          <a href={offer.letter_url} download>
            Download your offer letter (PDF)
          </a>
        </p>
      )}
      {offer.can_respond && !asking && (
        <div className="btn-row">
          <Button onClick={() => setAsking("accept")}>Accept the offer</Button>
          <Button variant="secondary" onClick={() => setAsking("decline")}>
            Decline the offer
          </Button>
        </div>
      )}
      {asking && (
        <div className="stack" role="group" aria-label={asking === "accept" ? "Confirm acceptance" : "Confirm declining"}>
          {asking === "accept" ? (
            <p>
              <strong>Accept this offer?</strong> This tells us you will take the position and cannot be undone here.
            </p>
          ) : (
            <>
              <p>
                <strong>Decline this offer?</strong> This cannot be undone here.
              </p>
              <label>
                Reason (optional)
                <select value={reason} onChange={(e) => setReason(e.target.value)}>
                  <option value={NO_REASON}>Choose a reason</option>
                  {offer.decline_reasons.map((r) => (
                    <option key={r} value={r}>
                      {r}
                    </option>
                  ))}
                </select>
              </label>
            </>
          )}
          {error && <Alert variant="error">{error}</Alert>}
          <div className="btn-row">
            <Button busy={busy} variant={asking === "accept" ? "primary" : "danger"} onClick={answer}>
              {asking === "accept" ? "Yes, accept" : "Yes, decline"}
            </Button>
            <Button variant="secondary" onClick={() => setAsking(null)}>
              Go back
            </Button>
          </div>
        </div>
      )}
      {!asking && error && <Alert variant="error">{error}</Alert>}
    </section>
  );
}
