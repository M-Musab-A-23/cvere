import { useEffect, useState } from "react";
import Alert from "../../../components/Alert.jsx";
import Button from "../../../components/Button.jsx";
import { Loading } from "../../../components/Spinner.jsx";
import { api } from "../../../api.js";
import useLoad from "../../../utils/useLoad.js";

function Editor({ feedback, onSave, onApprove, busy }) {
  const [strengths, setStrengths] = useState(feedback.strengths.map((s) => s.text));
  const [development, setDevelopment] = useState(feedback.development.map((s) => s.text));
  useEffect(() => {
    setStrengths(feedback.strengths.map((s) => s.text));
    setDevelopment(feedback.development.map((s) => s.text));
  }, [feedback]);
  const changed =
    strengths.some((t, i) => t !== feedback.strengths[i].text) || development.some((t, i) => t !== feedback.development[i].text);
  const approved = feedback.status === "approved";

  const point = (items, setItems, source, label) =>
    items.map((text, i) => (
      <label key={source[i].dimension_key} className="stack">
        <span>
          {label} · {source[i].name}
        </span>
        <textarea
          rows={2}
          value={text}
          onChange={(e) => setItems((all) => all.map((t, j) => (j === i ? e.target.value : t)))}
          aria-label={`${label}: ${source[i].name}`}
        />
      </label>
    ));

  return (
    <div className="stack">
      <p className="muted">
        Made from the decision packet. It names no scores, ranks, interviewers or other candidates. The candidate sees it only
        after you approve it, and any edit takes it off their page until you approve it again.
      </p>
      <fieldset className="stack">
        <legend>Strengths</legend>
        {point(strengths, setStrengths, feedback.strengths, "Strength")}
      </fieldset>
      <fieldset className="stack">
        <legend>Development areas</legend>
        {point(development, setDevelopment, feedback.development, "Development area")}
      </fieldset>
      <div className="btn-row">
        <Button variant="secondary" busy={busy === "save"} disabled={!changed} onClick={() => onSave(strengths, development)}>
          Save changes
        </Button>
        <Button busy={busy === "approve"} disabled={changed || approved} onClick={onApprove}>
          {approved ? "Approved and shown to the candidate" : "Approve and show to the candidate"}
        </Button>
      </div>
      {changed && <p className="muted">Save your changes before approving.</p>}
    </div>
  );
}

// Feedback for a candidate rejected after the interviews: prepare, edit, approve.
export default function FeedbackPanel({ applicationId }) {
  const { data, error, loading, reload } = useLoad(() => api.feedback(applicationId), [applicationId]);
  const [busy, setBusy] = useState(null);
  const [problem, setProblem] = useState(null);

  async function run(name, call) {
    setBusy(name);
    setProblem(null);
    try {
      await call();
      reload();
    } catch (err) {
      setProblem(err.message);
    } finally {
      setBusy(null);
    }
  }

  if (loading && !data) return <Loading />;
  if (error && !data) return <Alert variant="error">{error.message}</Alert>;
  const feedback = data.feedback;
  return (
    <section className="card stack" aria-label="Feedback for the candidate">
      <h3>Feedback for the candidate</h3>
      {problem && <Alert variant="error">{problem}</Alert>}
      {!feedback && (
        <>
          <p className="muted">Nothing is shown to the candidate until you prepare, check and approve feedback.</p>
          <div>
            <Button busy={busy === "prepare"} disabled={!data.can_prepare} onClick={() => run("prepare", () => api.prepareFeedback(applicationId))}>
              Prepare feedback
            </Button>
          </div>
        </>
      )}
      {feedback && (
        <>
          <Editor
            feedback={feedback}
            busy={busy}
            onSave={(s, d) => run("save", () => api.saveFeedback(applicationId, s, d))}
            onApprove={() => run("approve", () => api.approveFeedback(applicationId))}
          />
          <div>
            <Button variant="secondary" small busy={busy === "prepare"} onClick={() => run("prepare", () => api.prepareFeedback(applicationId))}>
              Start again from the packet
            </Button>
          </div>
        </>
      )}
    </section>
  );
}
