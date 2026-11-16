import { Badge } from "../../../../../components/ui/Badge";
import { formatDateTime } from "../../../../../utils/format.js";
import { Card } from "../../Card";
import { STAGE_LABELS, STAGE_TONES } from "../../constants";
import { OUTCOME_LABELS, STATUS_LABELS, STATUS_TONES, nextStep } from "./helpers";
import type { OfferStatus, Packet } from "./types";

type Props = { packet: Packet; offerStatus?: OfferStatus | null };

/** The top of the Decision tab: where the candidate stands, the decision so far, who approved it
 *  and when, and the next step a person has to take. */
export function DecisionSummary({ packet, offerStatus }: Props) {
  const latest = packet.decision;
  const approvals = packet.history.filter((d) => d.approved_by);
  return (
    <Card
      title="Decision summary"
      aside={<Badge tone={STAGE_TONES[packet.stage] ?? "neutral"}>{STAGE_LABELS[packet.stage] ?? packet.stage}</Badge>}
    >
      <dl className="m-0 grid gap-ds-sm text-body-s sm:grid-cols-[max-content_1fr] sm:gap-x-ds-md">
        <dt className="text-label-s text-ink-muted">Decision</dt>
        <dd className="m-0 flex flex-wrap items-center gap-2 text-ink">
          {latest ? (
            <>
              {OUTCOME_LABELS[latest.outcome] ?? latest.outcome}
              <Badge tone={STATUS_TONES[latest.status] ?? "neutral"}>{STATUS_LABELS[latest.status] ?? latest.status}</Badge>
              <span className="text-ink-muted">proposed by {latest.proposed_by}</span>
            </>
          ) : (
            <span className="text-ink-muted">No decision yet</span>
          )}
        </dd>
        <dt className="text-label-s text-ink-muted">Approvals</dt>
        <dd className="m-0 text-ink">
          {approvals.length === 0 ? (
            <span className="text-ink-muted">None yet</span>
          ) : (
            <ul className="m-0 flex list-none flex-col gap-1 p-0">
              {approvals.map((d) => (
                <li key={d.id}>
                  {d.status === "returned" ? "Returned" : "Approved"} by {d.approved_by}
                  {d.approved_at && <span className="text-ink-muted">, {formatDateTime(d.approved_at)}</span>}
                </li>
              ))}
            </ul>
          )}
        </dd>
        <dt className="text-label-s text-ink-muted">Next step</dt>
        <dd className="m-0 text-ink" data-testid="next-step">
          {nextStep(packet, offerStatus)}
        </dd>
      </dl>
    </Card>
  );
}
