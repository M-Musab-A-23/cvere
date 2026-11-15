import type { BadgeTone } from "../../components/ui/Badge";
import type { DashboardAttention } from "../../types/api";
import { formatDate } from "../../utils/format.js";
import { FLAG_LABELS, KIND_LABELS } from "./helpers";

export type AttentionBadge = { tone: BadgeTone; label: string };

export type AttentionItem = {
  key: string;
  badges: AttentionBadge[];
  title: string;
  detail: string;
  /** The page to open, under /app. */
  to?: string;
  /** For a failed background job: the job an admin can run again. */
  retryJobId?: number;
};

const plural = (n: number, one: string, many: string) => (n === 1 ? one : many);

/** Everything on the dashboard that wants a person, in the order it matters, as one list. Each
 *  candidate is named by the reference the server gives (for example CV-000012), never by name. */
export function attentionItems(a: DashboardAttention): AttentionItem[] {
  const items: AttentionItem[] = [];
  for (const o of a.offers_awaiting_approval ?? []) {
    items.push({
      key: `offer-${o.decision_id}`,
      badges: [{ tone: "info", label: "Approval" }],
      title: `Offer for ${o.label}`,
      detail: `${o.job_title}, proposed by ${o.proposed_by}${o.own ? " (yours: another admin has to approve it)" : ""}`,
      to: "/app/approvals",
    });
  }
  for (const f of a.fairness_flags ?? []) {
    items.push({
      key: `fairness-${f.job_id}`,
      badges: [{ tone: "accent", label: "Fairness" }],
      title: f.job_title,
      detail: `${f.flag_count} ${plural(f.flag_count, "flag", "flags")} in the fairness report (${f.attributes.join(", ")})`,
      to: `/app/fairness?job=${f.job_id}`,
    });
  }
  for (const r of a.review_requests ?? []) {
    items.push({
      key: `review-${r.review_id}`,
      badges: [{ tone: "info", label: "Review request" }],
      title: r.label,
      detail: `${r.job_title}: a candidate asks for a human review`,
      to: "/app/reviews",
    });
  }
  for (const d of a.against_panel ?? []) {
    items.push({
      key: `panel-${d.decision_id}`,
      badges: [{ tone: "warning", label: "Against panel" }],
      title: d.label,
      detail: `${d.job_title}: ${d.outcome} proposed by ${d.proposed_by}`,
      to: `/app/applications/${d.application_id}?tab=decision`,
    });
  }
  for (const d of a.old_holds ?? []) {
    items.push({
      key: `hold-${d.decision_id}`,
      badges: [{ tone: "neutral", label: "On hold over a week" }],
      title: d.label,
      detail: `${d.job_title}, since ${formatDate(d.proposed_at)}`,
      to: `/app/applications/${d.application_id}?tab=decision`,
    });
  }
  for (const r of a.rubrics) {
    items.push({
      key: `rubric-${r.rubric_id}`,
      badges: [{ tone: "neutral", label: "Rubric draft" }],
      title: r.job_title,
      detail: `Rubric version ${r.version} is a draft`,
      to: `/app/jobs/${r.job_id}`,
    });
  }
  for (const f of a.flagged) {
    items.push({
      key: `flagged-${f.application_id}`,
      badges: f.flags.map((flag) => ({ tone: "warning" as const, label: FLAG_LABELS[flag] ?? flag })),
      title: f.label,
      detail: `${f.job_title}, not yet decided`,
      to: `/app/applications/${f.application_id}`,
    });
  }
  for (const p of a.parse_failed) {
    items.push({
      key: `parse-${p.application_id}`,
      badges: [{ tone: "danger", label: "CV not read" }],
      title: p.label,
      detail: `${p.job_title}: the CV could not be read`,
      to: `/app/applications/${p.application_id}`,
    });
  }
  for (const job of a.failed_jobs) {
    items.push({
      key: `failed-${job.id}`,
      badges: [{ tone: "danger", label: "Failed job" }],
      title: KIND_LABELS[job.kind] ?? job.kind,
      detail: job.error ?? "failed",
      to: job.application_id ? `/app/applications/${job.application_id}` : undefined,
      retryJobId: job.id,
    });
  }
  return items;
}
