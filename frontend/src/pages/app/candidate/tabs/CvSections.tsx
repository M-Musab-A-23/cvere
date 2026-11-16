import { Card } from "../Card";
import type { VerifiedClaim } from "../types";
import { ClaimRow } from "./ClaimRow";
import { groupBySection } from "./sections";

/** The parsed CV as claims, a glass card per section. */
export function CvSections({ claims }: { claims: readonly VerifiedClaim[] }) {
  return (
    <>
      {groupBySection(claims).map((group) => (
        <Card key={group.id} title={group.title} subtitle={`${group.claims.length} ${group.claims.length === 1 ? "claim" : "claims"}`}>
          <ul className="m-0 flex list-none flex-col gap-ds-xs p-0">
            {group.claims.map((claim) => (
              <ClaimRow key={claim.claim_id} claim={claim} />
            ))}
          </ul>
        </Card>
      ))}
    </>
  );
}
