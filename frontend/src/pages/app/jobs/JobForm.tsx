import { useRef, useState, type FormEvent } from "react";
import { Button } from "../../../components/ui/Button";
import { Input } from "../../../components/ui/Input";
import { Select } from "../../../components/ui/Select";
import { Textarea } from "../../../components/ui/Textarea";
import { EMPLOYMENT_TYPES } from "../../../utils/format.js";
import {
  SHORTLIST_TARGET_MAX,
  SHORTLIST_TARGET_MIN,
  firstInvalid,
  toFormValues,
  toPayload,
  validateJob,
  type JobFormErrors,
  type JobFormValues,
} from "./jobFields";
import type { Job, JobPayload } from "./types";

type Props = {
  job?: Job | null;
  submitLabel: string;
  onSubmit: (payload: JobPayload) => Promise<unknown>;
  onCancel?: () => void;
};

const EMPLOYMENT_OPTIONS = Object.entries(EMPLOYMENT_TYPES as Record<string, string>).map(([value, label]) => ({ value, label }));

/** Used for creating a job and for editing a draft. It checks the fields before sending them and
 *  moves the focus to the first one that needs a change. */
export function JobForm({ job, submitLabel, onSubmit, onCancel }: Props) {
  const [values, setValues] = useState<JobFormValues>(() => toFormValues(job));
  const [errors, setErrors] = useState<JobFormErrors>({});
  const [busy, setBusy] = useState(false);
  const refs = useRef<Partial<Record<keyof JobFormValues, HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement | null>>>({});
  const set = (field: keyof JobFormValues) => (e: { target: { value: string } }) => {
    setValues((v) => ({ ...v, [field]: e.target.value }));
    if (errors[field]) setErrors((all) => ({ ...all, [field]: undefined }));
  };
  const bind = (field: keyof JobFormValues) => (el: HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement | null) => {
    refs.current[field] = el;
  };

  async function submit(event: FormEvent) {
    event.preventDefault();
    const found = validateJob(values);
    setErrors(found);
    const first = firstInvalid(found);
    if (first) {
      refs.current[first]?.focus();
      return;
    }
    setBusy(true);
    try {
      await onSubmit(toPayload(values));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate aria-label="Job details" className="flex flex-col gap-ds-md">
      <Input ref={bind("title")} label="Title" required value={values.title} onChange={set("title")} error={errors.title} />
      <div className="grid gap-ds-md md:grid-cols-2">
        <Input ref={bind("department")} label="Department" helper="Optional" value={values.department} onChange={set("department")} />
        <Input ref={bind("location")} label="Location" helper="Optional" value={values.location} onChange={set("location")} />
        <Select
          ref={bind("employment_type")}
          label="Employment type"
          value={values.employment_type}
          onChange={set("employment_type")}
          options={EMPLOYMENT_OPTIONS}
        />
        <Input ref={bind("closes_at")} label="Closing date" type="date" helper="Optional" value={values.closes_at} onChange={set("closes_at")} />
        <Input
          ref={bind("shortlist_target")}
          label="Shortlist target"
          type="number"
          min={SHORTLIST_TARGET_MIN}
          max={SHORTLIST_TARGET_MAX}
          step={1}
          helper="How many candidates the ranking suggests shortlisting. Leave blank for the default of 5."
          value={values.shortlist_target}
          onChange={set("shortlist_target")}
          error={errors.shortlist_target}
        />
      </div>
      <Textarea
        ref={bind("description")}
        label="Description"
        required
        rows={12}
        value={values.description}
        onChange={set("description")}
        error={errors.description}
      />
      <div className="flex flex-wrap gap-ds-xs">
        <Button type="submit" loading={busy}>
          {submitLabel}
        </Button>
        {onCancel && (
          <Button variant="ghost" onClick={onCancel} disabled={busy}>
            Cancel
          </Button>
        )}
      </div>
    </form>
  );
}
