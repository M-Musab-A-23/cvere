import { Card } from "../Card";
import type { CvPassage, VerifiedClaim } from "../types";
import { ClaimRow } from "./ClaimRow";
import { groupBySection } from "./sections";

type Props = {
  claims: readonly VerifiedClaim[];
  /** Each claim's CV passage, by claim ID; empty until the identity has been shown. */
  passages?: Readonly<Record<string, CvPassage>>;
  pageUrl?: string;
};

/** The parsed CV as claims, a glass card per section. */
export function CvSections({ claims, passages, pageUrl }: Props) {
  return (
    <>
      {groupBySection(claims).map((group) => (
        <Card key={group.id} title={group.title} subtitle={`${group.claims.length} ${group.claims.length === 1 ? "claim" : "claims"}`}>
          <ul className="m-0 flex list-none flex-col gap-ds-xs p-0">
            {group.claims.map((claim) => (
              <ClaimRow key={claim.claim_id} claim={claim} passage={passages?.[claim.claim_id]} pageUrl={pageUrl} />
            ))}
          </ul>
        </Card>
      ))}
    </>
  );
}
