import { TextLink } from "../../../components/ui/Button";
import { EvidenceItem } from "../../../components/ui/EvidenceItem";
import { Card } from "./Card";
import { checkedItems } from "./checkedItems";
import type { VerificationData } from "./types";

type Props = {
  applicationId: string;
  verification: VerificationData | null | undefined;
  /** How many items to list before the link to the whole Verification tab. */
  limit?: number;
};

/** "Evidence checked" (Figma "Candidate Assessment"): the claims that were checked against outside
 *  sources with how each came out, and a link to the Verification tab. Unverifiable is neutral and
 *  only contradicted is red. */
export function EvidenceSummary({ applicationId, verification, limit = 4 }: Props) {
  const href = `/app/candidates/${applicationId}?tab=verification`;
  const items = checkedItems(verification);
  let body;
  if (!verification) body = <p className="m-0 text-body-s text-ink-muted">The CV has not been read yet.</p>;
  else if (verification.status === "none") body = <p className="m-0 text-body-s text-ink-muted">Claims have not been verified yet.</p>;
  else if (verification.status === "skipped")
    body = <p className="m-0 text-body-s text-ink-muted">Verification is switched off, so no claim was checked against an outside source.</p>;
  else if (items.length === 0) body = <p className="m-0 text-body-s text-ink-muted">No claim has a recorded check.</p>;
  else
    body = (
      <ul className="m-0 flex list-none flex-col gap-2 p-0" aria-label="Checked claims">
        {items.slice(0, limit).map((item) => (
          <li key={item.claimId}>
            <EvidenceItem source={item.source} href={item.href} detail={item.detail} verdict={item.verdict} icon={item.icon} className="!shadow-none" />
          </li>
        ))}
      </ul>
    );
  return (
    <Card title="Evidence checked">
      {body}
      {verification && verification.status !== "none" && (
        <TextLink to={href}>{items.length > limit ? `View all ${items.length} checks` : "Open verification"}</TextLink>
      )}
    </Card>
  );
}
