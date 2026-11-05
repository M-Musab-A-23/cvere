import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import Alert from "../../components/Alert.jsx";
import { Loading } from "../../components/Spinner.jsx";
import { api } from "../../api.js";
import { formatDate } from "../../utils/format.js";
import useLoad from "../../utils/useLoad.js";
import BookInterview from "./BookInterview.jsx";
import DataRightsCard from "./DataRightsCard.jsx";
import { FeedbackCard, ReviewCard } from "./DecisionCards.jsx";
import OfferCard from "./OfferCard.jsx";
import SelfIdCard from "./SelfIdCard.jsx";

// The last step is the outcome: the answer to an offer. A candidate who was not selected stops at
// "Decision".
const STEPS = ["Received", "Under review", "Interview", "Decision", "Outcome"];
const STEP_OF_LABEL = {
  Received: 0,
  "Under review": 1,
  Interview: 2,
  "Decision made": 3,
  "Offer made": 3,
  "Offer accepted": 4,
  "Offer declined": 4,
};

export default function StatusPage() {
  const { token } = useParams();
  const { data, error, loading, reload } = useLoad(() => api.applicationStatus(token), [token]);
  const [deleted, setDeleted] = useState(null);

  // Once deleted the link no longer works, so the page shows only the confirmation.
  if (deleted)
    return (
      <div className="page--narrow" style={{ margin: "0 auto" }}>
        <h1>Application status</h1>
        <section className="card stack" aria-label="Application deleted">
          <h2>Your application has been deleted</h2>
          <Alert variant="success">{deleted.message}</Alert>
          <p className="muted">This status link no longer works.</p>
        </section>
        <Link to="/careers">Open positions</Link>
      </div>
    );

  if (loading && !data) return <Loading />;
  if (error && !data)
    return (
      <div className="page--narrow" style={{ margin: "0 auto" }}>
        <h1>Application status</h1>
        <Alert variant="error">
          {error.status === 404
            ? "We could not find an application for this link. Check that you copied the whole link."
            : error.message}
        </Alert>
        <Link to="/careers">Open positions</Link>
      </div>
    );

  const current = STEP_OF_LABEL[data.stage_label] ?? -1;
  const offered = ["Offer made", "Offer accepted", "Offer declined"].includes(data.stage_label) || data.offer;
  return (
    <div className="page--narrow" style={{ margin: "0 auto" }}>
      <h1>Application status</h1>
      <div className="card">
        <h2>{data.job_title}</h2>
        <p className="muted">Submitted {formatDate(data.submitted_at)}</p>
        <p>
          Current stage: <strong>{data.stage_label}</strong>
        </p>
        <ol className="progress" aria-label="Progress">
          {STEPS.map((step, i) => (
            <li
              key={step}
              className={[i <= current && "done", i === current && "current"].filter(Boolean).join(" ")}
              aria-current={i === current ? "step" : undefined}
            >
              {step}
            </li>
          ))}
        </ol>
        <p className="muted">
          People make every decision about your application. Once a decision has been made, you can ask for a
          person to review it.
        </p>
      </div>
      {offered && <OfferCard token={token} offer={data.offer} onChanged={reload} />}
      <FeedbackCard feedback={data.feedback} />
      <BookInterview token={token} interviews={data.interviews} onChanged={reload} />
      <ReviewCard token={token} review={data.review} onChanged={reload} />
      <SelfIdCard token={token} />
      <DataRightsCard token={token} retention={data.retention} onDeleted={setDeleted} />
    </div>
  );
}
