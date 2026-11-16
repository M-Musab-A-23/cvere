import { Link } from "react-router-dom";
import { Badge } from "../../../components/ui/Badge";
import { Button } from "../../../components/ui/Button";
import { Callout } from "../../../components/ui/Callout";
import { formatDateTime } from "../../../utils/format.js";
import { Brief, OpenIssues, Recommendations } from "../candidate/tabs/decision/PacketParts";
import { PacketTable } from "../candidate/tabs/decision/PacketTable";
import { level } from "../candidate/tabs/decision/helpers";
import type { Packet } from "../candidate/tabs/decision/types";
import type { ApprovalAction } from "./ApprovalDialog";

export type PendingOffer = {
  id: number;
  application_id: number;
  label: string;
  job_title: string;
  proposed_by: string;
  proposed_by_id: number;
  proposed_at: string | null;
  reason: string;
  against_panel: boolean;
  combined_fit: number | null;
  cv_fit: number | null;
  recommendations: Packet["recommendations"];
  panel_majority: Packet["panel_majority"];
  dimensions: Packet["dimensions"];
  open_issues: Packet["open_issues"];
  brief?: Packet["brief"] | null;
};

type Props = { item: PendingOffer; ownId: number | undefined; onAct: (action: ApprovalAction) => void };

/** One offer waiting for a second admin. The proposer sees why they cannot approve it; anyone else
 *  can approve it or return it with a note. */
export function ApprovalCard({ item, ownId, onAct }: Props) {
  const own = item.proposed_by_id === ownId;
  return (
    <article aria-label={`Offer for ${item.label}`} className="glass-card flex min-w-0 flex-col gap-ds-sm p-ds-lg">
      <div className="flex flex-wrap items-start justify-between gap-ds-sm">
        <div className="flex min-w-0 flex-col gap-1">
          <h2 className="text-h4 text-ink">
            <Link to={`/app/candidates/${item.application_id}?tab=decision`} className="focus-ring rounded-sm font-mono underline-offset-2 hover:underline">
              {item.label}
            </Link>
          </h2>
          <p className="m-0 text-body-s text-ink-secondary">
            {item.job_title} · proposed by <strong className="text-ink">{item.proposed_by}</strong>, {formatDateTime(item.proposed_at)} · combined fit{" "}
            <strong className="tabular-nums text-ink">{level(item.combined_fit)}</strong>
          </p>
        </div>
        <div className="flex flex-wrap gap-ds-xs">
          <Badge tone="info">Waiting for approval</Badge>
          {item.against_panel && <Badge tone="warning">Against panel</Badge>}
        </div>
      </div>
      <p className="m-0 text-body-s text-ink">
        <strong>Reason:</strong> {item.reason}
      </p>
      <Recommendations counts={item.recommendations} majority={item.panel_majority} />
      <details className="rounded-lg border border-line-subtle">
        <summary className="focus-ring cursor-pointer rounded-lg px-ds-md py-ds-sm text-label-m text-ink">Levels, open issues and brief</summary>
        <div className="flex flex-col gap-ds-sm border-t border-line-subtle p-ds-md">
          <PacketTable packet={{ dimensions: item.dimensions, cv_fit: item.cv_fit, combined_fit: item.combined_fit } as Packet} />
          <h3 className="text-label-m text-ink">Open issues</h3>
          <OpenIssues issues={item.open_issues} />
          {item.brief && (
            <>
              <h3 className="text-label-m text-ink">Brief</h3>
              <Brief brief={item.brief} applicationId={String(item.application_id)} />
            </>
          )}
        </div>
      </details>
      {own ? (
        <Callout tone="info" title="Another admin has to approve this">
          You proposed this offer, so another admin has to approve it.
        </Callout>
      ) : (
        <div className="flex flex-wrap gap-ds-xs">
          <Button onClick={() => onAct("approve")}>Approve the offer</Button>
          <Button variant="secondary" onClick={() => onAct("return")}>
            Return with a note
          </Button>
        </div>
      )}
    </article>
  );
}
