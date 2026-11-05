import { useEffect, useState } from "react";
import Alert from "../../components/Alert.jsx";
import Button from "../../components/Button.jsx";
import { api } from "../../api.js";
import { formatDate } from "../../utils/format.js";

// The voluntary self-identification questions. Every answer starts at "Prefer not to say".
export const QUESTIONS = [
  {
    key: "gender",
    label: "Gender",
    options: {
      woman: "Woman",
      man: "Man",
      non_binary: "Non-binary",
      self_describe: "I describe myself in another way",
      prefer_not: "Prefer not to say",
    },
  },
  {
    key: "age_band",
    label: "Age",
    options: {
      under_25: "Under 25",
      "25_34": "25 to 34",
      "35_44": "35 to 44",
      "45_plus": "45 or over",
      prefer_not: "Prefer not to say",
    },
  },
  {
    key: "disability",
    label: "Do you consider yourself to have a disability?",
    options: { yes: "Yes", no: "No", prefer_not: "Prefer not to say" },
  },
  {
    key: "first_generation_graduate",
    label: "Are you, or will you be, the first in your family to graduate from university?",
    options: { yes: "Yes", no: "No", prefer_not: "Prefer not to say" },
  },
];

const DEFAULTS = Object.fromEntries(QUESTIONS.map((q) => [q.key, "prefer_not"]));

// "Help us check our process is fair": optional questions, kept apart from the application.
export default function SelfIdCard({ token }) {
  const [view, setView] = useState(null);
  const [answers, setAnswers] = useState(DEFAULTS);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);

  useEffect(() => {
    let live = true;
    api
      .demographics(token)
      .then((data) => {
        if (!live) return;
        setView(data);
        setAnswers(data.answers || DEFAULTS);
      })
      .catch(() => live && setView(null));
    return () => {
      live = false;
    };
  }, [token]);

  if (!view) return null;

  async function run(action, message) {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const data = await action();
      setView(data);
      setAnswers(data.answers || DEFAULTS);
      setNotice(message);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  const saved = Boolean(view.answers);
  return (
    <section className="card stack" aria-label="Help us check our process is fair">
      <h2>Help us check our process is fair</h2>
      <p>
        These questions are optional. Answering them, or not, makes no difference to your application.
      </p>
      <ul>
        <li>Recruiters and interviewers never see your answers, and they are never used to score or rank anyone.</li>
        <li>
          We only look at them added up across many candidates, to check whether people from different groups move
          through our process at similar rates. Any group of fewer than 10 people is left out of those figures.
        </li>
        <li>You can change your answers until a final decision is made, and remove them at any time.</li>
      </ul>
      {QUESTIONS.map((q) => (
        <div className="field" key={q.key}>
          <label htmlFor={`selfid-${q.key}`}>{q.label}</label>
          <select
            id={`selfid-${q.key}`}
            value={answers[q.key]}
            disabled={!view.editable}
            onChange={(e) => setAnswers({ ...answers, [q.key]: e.target.value })}
          >
            {Object.entries(q.options).map(([value, text]) => (
              <option key={value} value={value}>
                {text}
              </option>
            ))}
          </select>
          {q.key === "gender" && (
            <p className="hint">If you describe yourself in another way, we keep only that choice, not a description.</p>
          )}
        </div>
      ))}
      {saved && <p className="muted">Answers saved {formatDate(view.submitted_at)}.</p>}
      {!view.editable && (
        <p className="muted">A final decision has been made, so the answers can no longer be changed. You can still remove them.</p>
      )}
      {error && <Alert variant="error">{error}</Alert>}
      {notice && <Alert variant="success">{notice}</Alert>}
      <div className="btn-row">
        {view.editable && (
          <Button busy={busy} onClick={() => run(() => api.saveDemographics(token, answers), "Thank you. Your answers are saved.")}>
            {saved ? "Update my answers" : "Save my answers"}
          </Button>
        )}
        {saved && (
          <Button
            variant="secondary"
            busy={busy}
            onClick={() => run(() => api.deleteDemographics(token), "Your answers have been removed.")}
          >
            Remove my answers
          </Button>
        )}
      </div>
    </section>
  );
}
