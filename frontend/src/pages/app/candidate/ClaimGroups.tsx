import { ClaimResult } from "./ClaimResult";
import { GROUP_TITLES, groupClaims } from "./verdictGroups";
import type { VerifiedClaim } from "./types";

/** The checked claims in a group per verdict. Each claim names what the candidate said and lists
 *  the checks that looked at it. Unverifiable is neutral and only contradicted is red. */
export function ClaimGroups({ claims }: { claims: readonly VerifiedClaim[] }) {
  const groups = groupClaims(claims);
  return (
    <ul className="m-0 flex list-none flex-col gap-ds-md p-0" aria-label="Checked claims">
      {groups.map(({ verdict, claims: inGroup }) => (
        <li key={verdict} aria-label={GROUP_TITLES[verdict]} className="flex flex-col gap-ds-xs">
          <h3 className="text-label-m text-ink">
            {GROUP_TITLES[verdict]} <span className="font-normal text-ink-muted">({inGroup.length})</span>
          </h3>
          <ul className="m-0 flex list-none flex-col gap-ds-sm p-0">
            {inGroup.map((claim) => (
              <li key={claim.claim_id} data-claim className="flex flex-col gap-2">
                <p className="m-0 flex flex-wrap items-baseline gap-2 text-body-s text-ink">
                  <span>{claim.text}</span>
                  <span className="font-mono text-mono-s text-ink-muted">{claim.claim_id.toUpperCase()}</span>
                </p>
                {claim.results.map((result, i) => (
                  <ClaimResult key={`${result.verifier}-${i}`} result={result} />
                ))}
              </li>
            ))}
          </ul>
        </li>
      ))}
    </ul>
  );
}
