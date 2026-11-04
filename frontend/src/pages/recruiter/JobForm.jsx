import { useState } from "react";
import Button from "../../components/Button.jsx";
import Field from "../../components/Field.jsx";
import { EMPLOYMENT_TYPES } from "../../utils/format.js";

export function toFormValues(job) {
  return {
    title: job?.title ?? "",
    department: job?.department ?? "",
    location: job?.location ?? "",
    employment_type: job?.employment_type ?? "full_time",
    closes_at: job?.closes_at ?? "",
    description: job?.description ?? "",
    shortlist_target: job?.shortlist_target != null ? String(job.shortlist_target) : "",
  };
}

export const SHORTLIST_TARGET_MIN = 1;
export const SHORTLIST_TARGET_MAX = 50;

// Blank means "use the default", so it is left out of the payload.
export function shortlistTargetProblem(raw) {
  const text = String(raw ?? "").trim();
  if (!text) return null;
  const value = Number(text);
  if (!Number.isInteger(value) || value < SHORTLIST_TARGET_MIN || value > SHORTLIST_TARGET_MAX) {
    return `Enter a whole number from ${SHORTLIST_TARGET_MIN} to ${SHORTLIST_TARGET_MAX}.`;
  }
  return null;
}

// Used for both creating a job and editing a draft. `onSubmit` receives the API payload.
export default function JobForm({ job, submitLabel, onSubmit, onCancel }) {
  const [values, setValues] = useState(toFormValues(job));
  const [errors, setErrors] = useState({});
  const [busy, setBusy] = useState(false);
  const set = (field) => (e) => setValues((v) => ({ ...v, [field]: e.target.value }));

  async function submit(event) {
    event.preventDefault();
    const found = {};
    if (!values.title.trim()) found.title = "Enter a job title.";
    if (!values.description.trim()) found.description = "Enter a job description.";
    const targetProblem = shortlistTargetProblem(values.shortlist_target);
    if (targetProblem) found.shortlist_target = targetProblem;
    setErrors(found);
    if (Object.keys(found).length) return;
    setBusy(true);
    try {
      await onSubmit({
        title: values.title.trim(),
        description: values.description.trim(),
        department: values.department.trim() || null,
        location: values.location.trim() || null,
        employment_type: values.employment_type,
        closes_at: values.closes_at || null,
        ...(values.shortlist_target.trim() ? { shortlist_target: Number(values.shortlist_target) } : {}),
      });
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate>
      <Field label="Title" required value={values.title} onChange={set("title")} error={errors.title} />
      <div className="form-grid form-grid--2">
        <Field label="Department" optional value={values.department} onChange={set("department")} />
        <Field label="Location" optional value={values.location} onChange={set("location")} />
        <Field label="Employment type" as="select" value={values.employment_type} onChange={set("employment_type")}>
          {Object.entries(EMPLOYMENT_TYPES).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </Field>
        <Field label="Closing date" type="date" optional value={values.closes_at} onChange={set("closes_at")} />
        <Field
          label="Shortlist target"
          type="number"
          optional
          min={SHORTLIST_TARGET_MIN}
          max={SHORTLIST_TARGET_MAX}
          step={1}
          hint="How many candidates the ranking suggests shortlisting. Leave blank for the default of 5."
          value={values.shortlist_target}
          onChange={set("shortlist_target")}
          error={errors.shortlist_target}
        />
      </div>
      <Field
        label="Description"
        as="textarea"
        required
        rows={12}
        value={values.description}
        onChange={set("description")}
        error={errors.description}
      />
      <div className="btn-row">
        <Button type="submit" busy={busy}>
          {submitLabel}
        </Button>
        {onCancel && (
          <Button variant="secondary" onClick={onCancel}>
            Cancel
          </Button>
        )}
      </div>
    </form>
  );
}
