import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../../../api.js";
import { PageHeader } from "../../../components/app/PageHeader";
import { Callout } from "../../../components/ui/Callout";
import { Icon } from "../../../components/ui/Icon";
import { useToast } from "../../../components/ui/Toast";
import { JobForm } from "./JobForm";
import type { Job, JobPayload } from "./types";

/** /app/jobs/new: a new job, saved as a draft. Publishing comes later, on the job page, once a
 *  rubric has been approved. */
export default function NewJob() {
  const navigate = useNavigate();
  const toast = useToast();
  const [error, setError] = useState<string | null>(null);

  async function create(payload: JobPayload) {
    setError(null);
    try {
      const job = (await api.createJob(payload)) as Job;
      toast.show({ message: "The job was saved as a draft" });
      navigate(`/app/jobs/${job.id}`);
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <div className="mx-auto flex w-full min-w-0 max-w-3xl flex-col gap-ds-md">
      <PageHeader
        before={
          <Link to="/app/jobs" className="focus-ring inline-flex w-fit items-center gap-1 rounded-sm text-label-m text-ink-secondary hover:text-ink">
            <Icon name="arrow-left" size={16} />
            All jobs
          </Link>
        }
        overline="Jobs"
        title="New job"
        description="The job is saved as a draft. Generate and approve a rubric, then publish."
      />
      <Callout tone="info" title="Publishing comes after the rubric">
        A job can be published only once its scoring rubric is approved. Save the draft, then generate and approve the rubric on
        the job page.
      </Callout>
      {error && (
        <Callout tone="danger" title="The job was not saved" role="alert">
          {error}
        </Callout>
      )}
      <section className="glass-card p-ds-lg">
        <JobForm submitLabel="Save draft" onSubmit={create} />
      </section>
    </div>
  );
}
