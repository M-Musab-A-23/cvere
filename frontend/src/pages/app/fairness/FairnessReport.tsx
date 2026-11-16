import { useState } from "react";
import { api } from "../../../api.js";
import { PageError } from "../../../components/app/PageError";
import { Callout } from "../../../components/ui/Callout";
import { Select } from "../../../components/ui/Select";
import { Skeleton } from "../../../components/ui/Skeleton";
import { formatDateTime } from "../../../utils/format.js";
import useLoad from "../../../utils/useLoad.js";
import { AttributeTable } from "./AttributeTable";
import { BandLegend } from "./BandMarker";
import { pValue, pct, type Flag, type Report } from "./fairnessFormat";

function FlagList({ flags, labels }: { flags: Flag[]; labels: Record<string, string> }) {
  if (!flags.length) {
    return (
      <Callout tone="success" title="No flags for this job">
        No group&apos;s rate is outside the band at any step.
      </Callout>
    );
  }
  return (
    <Callout tone="warning" title={`${flags.length} flag${flags.length > 1 ? "s" : ""} for this job`}>
      <ul className="m-0 list-disc mt-1 pl-5">
        {flags.map((f) => (
          <li key={`${f.transition}-${f.attribute}-${f.group}`}>
            {f.transition_label}, {f.attribute_label}: <strong>{labels[f.group] ?? f.group}</strong> impact ratio{" "}
            {f.impact_ratio === null ? "–" : f.impact_ratio.toFixed(2)}, p {pValue(f.p_value)}
            {f.band_verdict === "explained_by_fit" && " (explained by fit within bands)"}
            {f.band_verdict === "persists_within_bands" && " (persists within fit bands)"}
          </li>
        ))}
      </ul>
    </Callout>
  );
}

/** The fairness report of one job: who answered, the flags, and each step by attribute. */
export function FairnessReport({ jobId }: { jobId: number }) {
  const { data, error, loading, retry } = useLoad<Report>(() => api.fairnessReport(jobId) as Promise<Report>, [jobId]);
  const [step, setStep] = useState("applied_shortlisted");
  if (loading && !data) return <Skeleton className="h-64 w-full" />;
  if (!data) return <PageError title="The report could not be loaded" message={error?.message} onRetry={retry} />;
  const transition = data.transitions.find((t) => t.key === step) ?? data.transitions[0];
  const labels = data.group_labels;
  return (
    <div className="flex min-w-0 flex-col gap-ds-md">
      <p className="m-0 text-body-s text-ink">
        <strong className="tabular-nums">{pct(data.response_rate)}</strong> of {data.applicants} applicants answered at least one question.{" "}
        <span className="text-ink-muted">Generated {formatDateTime(data.generated_at)}.</span>
      </p>
      <FlagList flags={data.flags} labels={labels} />
      {transition && (
        <>
          <div className="flex flex-wrap items-end gap-ds-md">
            <Select label="Step" value={transition.key} onChange={(e) => setStep(e.target.value)} options={data.transitions.map((t) => ({ value: t.key, label: t.label }))} />
            <p className="m-0 pb-3 text-body-s text-ink-muted">
              {transition.considered} considered at this step
              {transition.pending > 0 && `; ${transition.pending} still waiting, not counted`}.
            </p>
          </div>
          <BandLegend />
          {transition.attributes.map((entry) => (
            <AttributeTable key={entry.attribute} entry={entry} labels={labels} />
          ))}
        </>
      )}
    </div>
  );
}
