import { Link } from "react-router-dom";
import { Badge } from "../../../../../components/ui/Badge";
import { RECOMMENDATION_LABELS } from "../../../interviews/shared/constants";
import type { Recommendation } from "../../../interviews/shared/types";
import type { BriefLine as Line, Packet } from "./types";

const ISSUE_LABELS: Record<string, string> = {
  must_have_gap: "Must-have gap",
  unaddressed_claim: "Claim not addressed",
  interviewers_disagree: "Interviewers disagree",
  bias_lint: "Bias-check warning",
};

/** What is still open before a decision: gaps, claims nobody asked about, disagreements. */
export function OpenIssues({ issues }: { issues: Packet["open_issues"] }) {
  if (!issues.length) return <p className="m-0 text-body-s text-ink-muted">No open issues.</p>;
  return (
    <ul aria-label="Open issues" className="m-0 flex list-none flex-col gap-ds-xs p-0">
      {issues.map((i, n) => (
        <li key={`${i.type}-${n}`} className="flex flex-wrap items-start gap-2 text-body-s text-ink-secondary">
          <Badge tone="warning">{ISSUE_LABELS[i.type] ?? i.type}</Badge>
          <span className="min-w-0 flex-1">{i.detail}</span>
        </li>
      ))}
    </ul>
  );
}

const ORDER: Recommendation[] = ["strong_yes", "yes", "no", "strong_no"];

/** How many interviewers said each recommendation, and what most of them said. */
export function Recommendations({ counts, majority }: { counts: Packet["recommendations"]; majority: Packet["panel_majority"] }) {
  return (
    <p className="m-0 flex flex-wrap items-center gap-x-ds-md gap-y-1 text-body-s text-ink-secondary">
      {ORDER.map((key) => (
        <span key={key}>
          {RECOMMENDATION_LABELS[key]}: <strong className="tabular-nums text-ink">{counts[key] ?? 0}</strong>
        </span>
      ))}
      {majority && (
        <span className="text-ink-muted">
          most interviewers said <strong className="text-ink">{majority}</strong>
        </span>
      )}
    </p>
  );
}

function BriefItem({ line, applicationId }: { line: Line; applicationId: string }) {
  const ref = line.refs?.[0] ?? {};
  const where = ref.dimension ? `dimension ${ref.dimension}` : ref.claim ? `claim ${ref.claim}` : ref.scorecard ? `scorecard ${ref.scorecard}` : "";
  return (
    <li className="text-body-s text-ink-secondary">
      {line.text} <span className="font-mono text-mono-s text-ink-muted">[{where}]</span>
      {ref.claim && (
        <>
          {" "}
          <Link to={`/app/candidates/${applicationId}?tab=verification`} className="focus-ring rounded-sm text-accent underline">
            claim
          </Link>
        </>
      )}
    </li>
  );
}

/** The deterministic brief: every line says which dimension, claim or scorecard it comes from. */
export function Brief({ brief, applicationId }: { brief: Packet["brief"]; applicationId: string }) {
  return (
    <div className="grid gap-ds-md md:grid-cols-2">
      <section aria-label="Strengths" className="flex flex-col gap-ds-xs">
        <h4 className="text-label-m text-ink">Strengths</h4>
        <ul className="m-0 list-disc flex flex-col gap-1 pl-5">
          {brief.strengths.map((l, n) => (
            <BriefItem key={n} line={l} applicationId={applicationId} />
          ))}
          {brief.strengths.length === 0 && <li className="text-body-s text-ink-muted">No scored dimension.</li>}
        </ul>
      </section>
      <section aria-label="Concerns" className="flex flex-col gap-ds-xs">
        <h4 className="text-label-m text-ink">Concerns</h4>
        <ul className="m-0 list-disc flex flex-col gap-1 pl-5">
          {brief.concerns.map((l, n) => (
            <BriefItem key={n} line={l} applicationId={applicationId} />
          ))}
          {brief.concerns.length === 0 && <li className="text-body-s text-ink-muted">None.</li>}
        </ul>
      </section>
    </div>
  );
}
