import { useState } from "react";
import { Link } from "react-router-dom";
import Alert from "../../../components/Alert.jsx";
import Button from "../../../components/Button.jsx";
import EmptyState from "../../../components/EmptyState.jsx";
import Field from "../../../components/Field.jsx";
import { Loading } from "../../../components/Spinner.jsx";
import { api } from "../../../api.js";
import { useAuth } from "../../../auth/AuthContext.jsx";
import { formatDateTime } from "../../../utils/format.js";
import useLoad from "../../../utils/useLoad.js";
import { Brief, OpenIssues, PacketTable, Recommendations } from "./PacketView.jsx";
import { MIN_NOTE, level } from "./helpers.js";

function Pending({ item, ownId, onDone }) {
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(null);
  const [error, setError] = useState(null);
  const own = item.proposed_by_id === ownId;

  async function run(name, call) {
    setBusy(name);
    setError(null);
    try {
      await call();
      onDone();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(null);
    }
  }

  return (
    <article className="card stack" aria-label={`Offer for ${item.label}`}>
      <div className="row-between">
        <h2>
          <Link to={`/recruiter/applications/${item.application_id}?tab=decision`}>{item.candidate}</Link>{" "}
          <span className="muted">({item.label})</span>
        </h2>
        {item.against_panel && <span className="badge badge--warn">Against panel</span>}
      </div>
      <p>
        {item.job_title} · proposed by <strong>{item.proposed_by}</strong>, {formatDateTime(item.proposed_at)} · combined fit{" "}
        <strong>{level(item.combined_fit)}</strong>
      </p>
      <p>
        <strong>Reason:</strong> {item.reason}
      </p>
      <Recommendations counts={item.recommendations} majority={item.panel_majority} />
      <details>
        <summary>Levels, open issues and brief</summary>
        <div className="stack">
          <PacketTable packet={{ dimensions: item.dimensions, cv_fit: item.cv_fit, combined_fit: item.combined_fit }} />
          <h4>Open issues</h4>
          <OpenIssues issues={item.open_issues} />
          {item.brief && (
            <>
              <h4>Brief</h4>
              <Brief brief={item.brief} applicationId={item.application_id} />
            </>
          )}
        </div>
      </details>
      {own ? (
        <Alert variant="info">You proposed this offer, so another admin has to approve it.</Alert>
      ) : (
        <>
          <Field
            label="Note"
            as="textarea"
            rows={2}
            value={note}
            onChange={(e) => setNote(e.target.value)}
            hint={`Optional when you approve; at least ${MIN_NOTE} characters when you return the offer.`}
          />
          {error && <Alert variant="error">{error}</Alert>}
          <div className="btn-row">
            <Button busy={busy === "approve"} onClick={() => run("approve", () => api.approveDecision(item.id, note))}>
              Approve the offer
            </Button>
            <Button
              variant="secondary"
              busy={busy === "return"}
              disabled={note.trim().length < MIN_NOTE}
              onClick={() => run("return", () => api.returnDecision(item.id, note))}
            >
              Return with a note
            </Button>
          </div>
        </>
      )}
    </article>
  );
}

// Offers waiting for an admin other than the proposer.
export default function Approvals() {
  const { user } = useAuth();
  const { data, error, loading, reload } = useLoad(() => api.pendingDecisions(), []);
  if (loading && !data) return <Loading />;
  if (error && !data) return <Alert variant="error">{error.message}</Alert>;
  return (
    <div className="stack">
      <div className="page-head">
        <h1>Approvals</h1>
      </div>
      {data.length === 0 ? (
        <EmptyState title="No offers are waiting">Offers proposed by a recruiter or an admin appear here.</EmptyState>
      ) : (
        data.map((item) => <Pending key={item.id} item={item} ownId={user.id} onDone={reload} />)
      )}
    </div>
  );
}
