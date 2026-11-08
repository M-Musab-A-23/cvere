import { useEffect, useState } from "react";
import { Button, Callout, SectionCard, Select } from "../../components/ui";
import { api } from "../../api.js";
import { formatDate } from "../../utils/format.js";

type Question = { key: string; label: string; options: Record<string, string> };

// The voluntary self-identification questions. Every answer starts at "Prefer not to say".
export const QUESTIONS: Question[] = [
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

type Answers = Record<string, string>;
type View = { answers: Answers | null; submitted_at: string | null; editable: boolean };

const DEFAULTS: Answers = Object.fromEntries(QUESTIONS.map((q) => [q.key, "prefer_not"]));

// "Help us check our process is fair": optional questions, kept apart from the application.
export default function SelfIdCard({ token }: { token: string }) {
  const [view, setView] = useState<View | null>(null);
  const [answers, setAnswers] = useState<Answers>(DEFAULTS);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    api
      .demographics(token)
      .then((data: View) => {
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

  async function run(action: () => Promise<View>, message: string) {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const data = await action();
      setView(data);
      setAnswers(data.answers || DEFAULTS);
      setNotice(message);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const saved = Boolean(view.answers);
  return (
    <SectionCard title="Help us check our process is fair" icon="scale">
      <p className="text-body-s text-ink-muted">
        These questions are optional. Answering them, or not, makes no difference to your application.
      </p>
      <ul className="m-0 flex list-disc flex-col gap-1 pl-5 text-body-s text-ink-muted">
        <li>Recruiters and interviewers never see your answers, and they are never used to score or rank anyone.</li>
        <li>
          We only look at them added up across many candidates, to check whether people from different groups move
          through our process at similar rates. Any group of fewer than 10 people is left out of those figures.
        </li>
        <li>You can change your answers until a final decision is made, and remove them at any time.</li>
      </ul>
      <div className="grid gap-4 sm:grid-cols-2">
        {QUESTIONS.map((q) => (
          <Select
            key={q.key}
            label={q.label}
            value={answers[q.key]}
            disabled={!view.editable}
            onChange={(e) => setAnswers({ ...answers, [q.key]: e.target.value })}
            options={Object.entries(q.options).map(([value, label]) => ({ value, label }))}
            helper={
              q.key === "gender"
                ? "If you describe yourself in another way, we keep only that choice, not a description."
                : undefined
            }
          />
        ))}
      </div>
      {saved && <p className="text-label-s text-ink-muted">Answers saved {formatDate(view.submitted_at)}.</p>}
      {!view.editable && (
        <p className="text-label-s text-ink-muted">
          A final decision has been made, so the answers can no longer be changed. You can still remove them.
        </p>
      )}
      {error && (
        <Callout tone="danger" title="That did not work" role="alert">
          {error}
        </Callout>
      )}
      {notice && <Callout tone="success" role="status" title={notice} />}
      <div className="flex flex-wrap gap-3">
        {view.editable && (
          <Button
            variant="secondary"
            loading={busy}
            onClick={() => run(() => api.saveDemographics(token, answers), "Thank you. Your answers are saved.")}
          >
            {saved ? "Update my answers" : "Save my answers"}
          </Button>
        )}
        {saved && (
          <Button
            variant="ghost"
            loading={busy}
            onClick={() => run(() => api.deleteDemographics(token), "Your answers have been removed.")}
          >
            Remove my answers
          </Button>
        )}
      </div>
    </SectionCard>
  );
}
