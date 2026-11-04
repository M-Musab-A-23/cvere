import { Link, useParams } from "react-router-dom";
import Alert from "../../components/Alert.jsx";
import { Loading } from "../../components/Spinner.jsx";
import { api } from "../../api.js";
import { formatDate } from "../../utils/format.js";
import useLoad from "../../utils/useLoad.js";
import BookInterview from "./BookInterview.jsx";

const STEPS = ["Received", "Under review", "Interview", "Decision made"];

export default function StatusPage() {
  const { token } = useParams();
  const { data, error, loading, reload } = useLoad(() => api.applicationStatus(token), [token]);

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

  const current = STEPS.indexOf(data.stage_label);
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
          People make every decision about your application. You can ask for a human review at any
          time.
        </p>
      </div>
      <BookInterview token={token} interviews={data.interviews} onChanged={reload} />
    </div>
  );
}
