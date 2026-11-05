import { useState } from "react";
import { Link } from "react-router-dom";
import Alert from "../../../components/Alert.jsx";
import Button from "../../../components/Button.jsx";
import EmptyState from "../../../components/EmptyState.jsx";
import Field from "../../../components/Field.jsx";
import { Loading } from "../../../components/Spinner.jsx";
import { api } from "../../../api.js";
import { formatDateTime } from "../../../utils/format.js";
import useLoad from "../../../utils/useLoad.js";

export const MIN_RESPONSE = 20;

function Request({ item, onDone }) {
  const [outcome, setOutcome] = useState("upheld");
  const [response, setResponse] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  async function resolve() {
    setBusy(true);
    setError(null);
    try {
      await api.resolveReview(item.id, outcome, response);
      onDone();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <article className="card stack" aria-label={`Review request for ${item.label}`}>
      <h2>
        <Link to={`/recruiter/applications/${item.application_id}?tab=decision`}>{item.candidate}</Link>{" "}
        <span className="muted">({item.label})</span>
      </h2>
      <p className="muted">
        {item.job_title} · asked {formatDateTime(item.created_at)}
      </p>
      <blockquote>{item.message ?? <span className="muted">The candidate left no message.</span>}</blockquote>
      {item.status === "open" ? (
        <>
          <fieldset>
            <legend>Outcome</legend>
            <label>
              <input type="radio" name={`outcome-${item.id}`} checked={outcome === "upheld"} onChange={() => setOutcome("upheld")} />{" "}
              Upheld: the decision stands
            </label>{" "}
            <label>
              <input type="radio" name={`outcome-${item.id}`} checked={outcome === "changed"} onChange={() => setOutcome("changed")} />{" "}
              Changed: decide again
            </label>
          </fieldset>
          <Field
            label="Response to the candidate"
            as="textarea"
            rows={3}
            value={response}
            onChange={(e) => setResponse(e.target.value)}
            hint={`The candidate reads this. At least ${MIN_RESPONSE} characters.`}
          />
          {outcome === "changed" && (
            <p className="muted">The application goes back so that you can record a new decision in the usual way.</p>
          )}
          {error && <Alert variant="error">{error}</Alert>}
          <div>
            <Button busy={busy} disabled={response.trim().length < MIN_RESPONSE} onClick={resolve}>
              Resolve the request
            </Button>
          </div>
        </>
      ) : (
        <p>
          <span className="badge badge--ok">{item.outcome}</span> by {item.resolved_by}: {item.response}
        </p>
      )}
    </article>
  );
}

// Candidates' requests for a human review of a decision.
export default function ReviewRequests() {
  const [filter, setFilter] = useState("open");
  const { data, error, loading, reload } = useLoad(() => api.reviewRequests(filter), [filter]);
  return (
    <div className="stack">
      <div className="page-head">
        <h1>Review requests</h1>
        <label>
          Show{" "}
          <select value={filter} onChange={(e) => setFilter(e.target.value)} aria-label="Which requests">
            <option value="open">Open</option>
            <option value="all">All</option>
          </select>
        </label>
      </div>
      {loading && !data && <Loading />}
      {error && !data && <Alert variant="error">{error.message}</Alert>}
      {data &&
        (data.length === 0 ? (
          <EmptyState title="No review requests">When a candidate asks for a human review, it appears here.</EmptyState>
        ) : (
          data.map((item) => <Request key={`${item.id}-${item.status}`} item={item} onDone={reload} />)
        ))}
    </div>
  );
}
