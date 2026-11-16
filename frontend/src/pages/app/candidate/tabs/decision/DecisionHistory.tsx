import { Badge } from "../../../../../components/ui/Badge";
import { formatDateTime } from "../../../../../utils/format.js";
import { Card } from "../../Card";
import { OUTCOME_LABELS, STATUS_LABELS, STATUS_TONES } from "./helpers";
import type { DecisionRecord } from "./types";

/** Every decision recorded for this candidate, with its reason and who approved or returned it. */
export function DecisionHistory({ history }: { history: readonly DecisionRecord[] }) {
  if (history.length === 0) return null;
  return (
    <Card title="Decisions so far">
      <ul className="m-0 flex list-none flex-col gap-ds-sm p-0">
        {history.map((d) => (
          <li key={d.id} className="flex flex-col gap-1 border-b border-line-subtle pb-ds-sm last:border-b-0 last:pb-0">
            <p className="m-0 flex flex-wrap items-center gap-2 text-body-s text-ink">
              <strong>{OUTCOME_LABELS[d.outcome] ?? d.outcome}</strong>
              <Badge tone={STATUS_TONES[d.status] ?? "neutral"}>{STATUS_LABELS[d.status] ?? d.status}</Badge>
              {d.against_panel && <Badge tone="warning">Against panel</Badge>}
            </p>
            <p className="m-0 text-body-s text-ink-secondary">
              <span className="text-ink-muted">
                {d.proposed_by}, {formatDateTime(d.proposed_at)}:
              </span>{" "}
              {d.reason}
            </p>
            {d.approved_by && (
              <p className="m-0 text-body-s text-ink-muted">
                {d.status === "returned" ? "Returned" : "Approved"} by {d.approved_by}
                {d.approval_note ? `: ${d.approval_note}` : ""}
              </p>
            )}
          </li>
        ))}
      </ul>
    </Card>
  );
}
