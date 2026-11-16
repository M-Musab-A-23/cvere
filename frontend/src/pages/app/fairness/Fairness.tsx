import { useEffect } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../../../api.js";
import { PageError } from "../../../components/app/PageError";
import { PageHeader } from "../../../components/app/PageHeader";
import { EmptyState } from "../../../components/ui/EmptyState";
import { Select } from "../../../components/ui/Select";
import { Skeleton } from "../../../components/ui/Skeleton";
import useLoad from "../../../utils/useLoad.js";
import { FairnessReport } from "./FairnessReport";
import type { JobSummary } from "./fairnessFormat";

function HowToRead() {
  return (
    <details className="glass-card p-ds-md">
      <summary className="focus-ring cursor-pointer rounded-sm text-label-m text-ink">How to read this page</summary>
      <ul className="m-0 list-disc mt-ds-xs flex flex-col gap-1 pl-5 text-body-s text-ink-secondary">
        <li>Only candidates who chose to answer are included, and only in totals. No one here can see any candidate&apos;s answers.</li>
        <li>
          <strong className="text-ink">Rate</strong> is selected divided by considered. Candidates still waiting at a step are not counted.
        </li>
        <li>
          <strong className="text-ink">Impact ratio</strong> is a group&apos;s rate divided by the highest group&apos;s rate. It is flagged outside 0.8 to
          1.25 (the four-fifths rule).
        </li>
        <li>
          <strong className="text-ink">p-value</strong> (Fisher&apos;s exact test, each group against the others): under 0.05 means a gap this large
          would rarely happen by chance. With small groups, a flag with a large p-value may well be chance.
        </li>
        <li>Groups of fewer than 10 people are never shown or compared, to keep the figures meaningful and to protect privacy.</li>
        <li>
          <strong className="text-ink">A flag is a prompt to look closer, not proof of bias.</strong> The fit bands help tell a gap the CV evidence
          explains from one between candidates of similar fit.
        </li>
      </ul>
    </details>
  );
}

/** /app/fairness (admins): whether candidates from different groups move through each step at
 *  similar rates, from the answers candidates chose to give. */
export default function Fairness() {
  const [params, setParams] = useSearchParams();
  const { data: jobs, error, loading, retry } = useLoad<JobSummary[]>(() => api.fairnessSummary() as Promise<JobSummary[]>, []);
  const chosen = Number(params.get("job")) || null;
  const jobId = chosen ?? (jobs && jobs.length ? (jobs.find((j) => j.flag_count) ?? jobs[0]).job_id : null);

  useEffect(() => {
    if (!chosen && jobId) setParams({ job: String(jobId) }, { replace: true });
  }, [chosen, jobId, setParams]);

  let body;
  if (loading && !jobs) body = <Skeleton className="h-64 w-full" />;
  else if (!jobs) body = <PageError title="The fairness summary could not be loaded" message={error?.message} onRetry={retry} />;
  else if (jobs.length === 0)
    body = (
      <EmptyState title="No applications yet" icon="scale">
        The report appears once a job has applicants.
      </EmptyState>
    );
  else
    body = (
      <>
        <Select
          label="Job"
          value={String(jobId ?? "")}
          onChange={(e) => setParams({ job: e.target.value })}
          options={jobs.map((j) => ({ value: String(j.job_id), label: `${j.title}${j.flag_count ? ` (${j.flag_count} flag${j.flag_count > 1 ? "s" : ""})` : ""}` }))}
          className="max-w-md"
        />
        {jobId && <FairnessReport key={jobId} jobId={jobId} />}
      </>
    );

  return (
    <div className="flex min-w-0 flex-col gap-ds-md">
      <PageHeader
        overline="Insight"
        title="Fairness monitor"
        description="Whether candidates from different groups move through each step at similar rates, from the answers candidates chose to give."
      />
      <HowToRead />
      {body}
    </div>
  );
}
