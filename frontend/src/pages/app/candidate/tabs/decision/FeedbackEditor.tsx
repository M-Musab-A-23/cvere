import { useEffect, useState } from "react";
import { Button } from "../../../../../components/ui/Button";
import { Textarea } from "../../../../../components/ui/Textarea";
import type { Feedback, FeedbackPoint } from "./types";

type Props = {
  feedback: Feedback;
  busy: string | null;
  onSave: (strengths: string[], development: string[]) => void;
  onApprove: () => void;
};

function Points({
  legend,
  label,
  items,
  source,
  onChange,
}: {
  legend: string;
  label: string;
  items: string[];
  source: FeedbackPoint[];
  onChange: (next: string[]) => void;
}) {
  return (
    <fieldset className="m-0 flex min-w-0 flex-col gap-ds-sm border-0 p-0">
      <legend className="mb-1 p-0 text-label-m text-ink">{legend}</legend>
      {items.map((text, i) => (
        <Textarea
          key={source[i].dimension_key}
          label={`${label}: ${source[i].name}`}
          rows={2}
          value={text}
          onChange={(e) => onChange(items.map((t, j) => (j === i ? e.target.value : t)))}
        />
      ))}
    </fieldset>
  );
}

/** Edit the prepared feedback, save it, then approve it to show it to the candidate. */
export function FeedbackEditor({ feedback, busy, onSave, onApprove }: Props) {
  const [strengths, setStrengths] = useState(feedback.strengths.map((s) => s.text));
  const [development, setDevelopment] = useState(feedback.development.map((s) => s.text));
  useEffect(() => {
    setStrengths(feedback.strengths.map((s) => s.text));
    setDevelopment(feedback.development.map((s) => s.text));
  }, [feedback]);
  const changed =
    strengths.some((t, i) => t !== feedback.strengths[i].text) || development.some((t, i) => t !== feedback.development[i].text);
  const approved = feedback.status === "approved";

  return (
    <div className="flex flex-col gap-ds-md">
      <p className="m-0 text-body-s text-ink-muted">
        Made from the decision packet. It names no scores, ranks, interviewers or other candidates. The candidate sees it only after
        you approve it, and any edit takes it off their page until you approve it again.
      </p>
      <Points legend="Strengths" label="Strength" items={strengths} source={feedback.strengths} onChange={setStrengths} />
      <Points legend="Development areas" label="Development area" items={development} source={feedback.development} onChange={setDevelopment} />
      <div className="flex flex-wrap items-center gap-ds-xs">
        <Button variant="secondary" loading={busy === "save"} disabled={!changed} onClick={() => onSave(strengths, development)}>
          Save changes
        </Button>
        <Button loading={busy === "approve"} disabled={changed || approved} onClick={onApprove}>
          {approved ? "Approved and shown to the candidate" : "Approve and show to the candidate"}
        </Button>
        {changed && <span className="text-label-s text-ink-muted">Save your changes before approving.</span>}
      </div>
    </div>
  );
}
