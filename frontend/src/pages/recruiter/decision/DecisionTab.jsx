import { useState } from "react";
import Alert from "../../../components/Alert.jsx";
import Button from "../../../components/Button.jsx";
import { Loading } from "../../../components/Spinner.jsx";
import { api } from "../../../api.js";
import { formatDateTime } from "../../../utils/format.js";
import useLoad from "../../../utils/useLoad.js";
import DecisionForm from "./DecisionForm.jsx";
import FeedbackPanel from "./FeedbackPanel.jsx";
import OfferPanel from "./OfferPanel.jsx";
import PacketView from "./PacketView.jsx";
import { OUTCOME_LABELS, STATUS_LABELS } from "./helpers.js";

function DecisionRecord({ decision }) {
  return (
    <li className="decision-record">
      <strong>{OUTCOME_LABELS[decision.outcome] ?? decision.outcome}</strong>{" "}
      <span className="badge badge--info">{STATUS_LABELS[decision.status] ?? decision.status}</span>
      {decision.against_panel && <span className="badge badge--warn">Against panel</span>}
      <br />
      <span className="muted">
        {decision.proposed_by}, {formatDateTime(decision.proposed_at)}: {decision.reason}
      </span>
      {decision.approved_by && (
        <>
          <br />
          <span className="muted">
            {decision.status === "returned" ? "Returned" : "Approved"} by {decision.approved_by}
            {decision.approval_note ? `: ${decision.approval_note}` : ""}
          </span>
        </>
      )}
    </li>
  );
}

// The decision tab: the packet, the decision form, and what follows a decision (offer, feedback).
export default function DecisionTab({ applicationId, onChange }) {
  const { data: packet, error, loading, reload } = useLoad(() => api.decisionPacket(applicationId), [applicationId]);
  const [problem, setProblem] = useState(null);
  const [busy, setBusy] = useState(false);

  if (loading && !packet) return <Loading />;
  if (error && !packet)
    return (
      <Alert variant={error.status === 409 ? "info" : "error"}>
        {error.status === 409 ? "The decision packet is available once the interviews are done." : error.message}
      </Alert>
    );

  const changed = () => {
    reload();
    onChange?.();
  };
  async function decide(values) {
    await api.makeDecision(applicationId, values);
    changed();
  }
  async function release() {
    setBusy(true);
    setProblem(null);
    try {
      await api.releaseHold(applicationId);
      changed();
    } catch (err) {
      setProblem(err.message);
    } finally {
      setBusy(false);
    }
  }

  const stage = packet.stage;
  const latest = packet.decision;
  return (
    <div className="stack" aria-label="Decision">
      <section className="card stack" aria-label="Decision packet">
        <h3>Decision packet</h3>
        <PacketView packet={packet} applicationId={applicationId} />
      </section>

      {packet.history.length > 0 && (
        <section className="card" aria-label="Decisions so far">
          <h3>Decisions so far</h3>
          <ul className="plain-list">
            {packet.history.map((d) => (
              <DecisionRecord key={d.id} decision={d} />
            ))}
          </ul>
        </section>
      )}

      {packet.can_decide && (
        <section className="card" aria-label="Make a decision">
          <h3>Make a decision</h3>
          <DecisionForm packet={packet} onDecide={decide} />
        </section>
      )}
      {stage === "decision_pending" && (
        <Alert variant="info">The offer is waiting for approval by an admin other than {latest?.proposed_by}.</Alert>
      )}
      {stage === "on_hold" && (
        <section className="card stack" aria-label="On hold">
          <p>This candidate is on hold.</p>
          {problem && <Alert variant="error">{problem}</Alert>}
          <div>
            <Button busy={busy} onClick={release}>
              Release the hold
            </Button>
          </div>
        </section>
      )}
      {["offered", "hired", "offer_declined"].includes(stage) && <OfferPanel applicationId={applicationId} onChange={changed} />}
      {stage === "rejected" && packet.history.some((d) => d.outcome === "reject") && <FeedbackPanel applicationId={applicationId} />}
    </div>
  );
}
