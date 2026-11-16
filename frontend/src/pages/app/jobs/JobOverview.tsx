import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../../api.js";
import { Button } from "../../../components/ui/Button";
import { Callout } from "../../../components/ui/Callout";
import { useToast } from "../../../components/ui/Toast";
import { EMPLOYMENT_TYPES, formatDate } from "../../../utils/format.js";
import { Card } from "../candidate/Card";
import { JobForm } from "./JobForm";
import type { Job } from "./types";

type Props = { job: Job; staff: boolean; onSaved: () => void };

/** The job's details. A draft can be edited; once published, the details are fixed. */
export function JobOverview({ job, staff, onSaved }: Props) {
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const toast = useToast();
  const facts = [
    job.department,
    job.location,
    (EMPLOYMENT_TYPES as Record<string, string>)[job.employment_type] ?? job.employment_type,
    job.closes_at ? `Closes ${formatDate(job.closes_at)}` : null,
    job.published_at ? `Published ${formatDate(job.published_at)}` : null,
    `Shortlist target ${job.shortlist_target}`,
  ].filter(Boolean) as string[];

  return (
    <Card
      title="Details"
      aside={
        staff && job.status === "draft" && !editing ? (
          <Button variant="secondary" onClick={() => setEditing(true)}>
            Edit
          </Button>
        ) : undefined
      }
    >
      {error && (
        <Callout tone="danger" title="The job was not saved" role="alert">
          {error}
        </Callout>
      )}
      {editing ? (
        <JobForm
          job={job}
          submitLabel="Save changes"
          onCancel={() => setEditing(false)}
          onSubmit={async (payload) => {
            setError(null);
            try {
              await api.updateJob(job.id, payload);
              toast.show({ message: "Job saved" });
              setEditing(false);
              onSaved();
            } catch (err) {
              setError((err as Error).message);
            }
          }}
        />
      ) : (
        <>
          <ul className="m-0 flex list-none flex-wrap gap-x-ds-md gap-y-1 p-0 text-label-m text-ink-secondary" aria-label="Job facts">
            {facts.map((fact) => (
              <li key={fact}>{fact}</li>
            ))}
          </ul>
          <p className="m-0 whitespace-pre-line text-body-s text-ink">{job.description}</p>
          {job.status === "open" && (
            <p className="m-0">
              <Link to={`/careers/${job.id}`} className="focus-ring rounded-sm text-body-s text-accent underline">
                View public posting
              </Link>
            </p>
          )}
        </>
      )}
    </Card>
  );
}
