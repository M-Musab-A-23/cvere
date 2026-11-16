import type { Verdict, VerifiedClaim } from "./types";

/** Contradicted first, because it is what a person has to look at; unverifiable last, because it
 *  only means a claim is not confirmed. */
export const GROUP_ORDER: readonly Verdict[] = ["contradicted", "supported", "partly_supported", "unverifiable", "unchecked"];

export const GROUP_TITLES: Record<Verdict, string> = {
  contradicted: "Contradicted",
  supported: "Supported",
  partly_supported: "Partly supported",
  unverifiable: "Unverifiable",
  unchecked: "Unchecked",
};

export type ClaimGroup = { verdict: Verdict; claims: VerifiedClaim[] };

/** The claim's own verdict, or the first check's when the claim has none yet. */
export function claimVerdict(claim: VerifiedClaim): Verdict {
  return claim.verdict ?? claim.results[0]?.verdict ?? "unchecked";
}

/** The claims that have a recorded check, grouped by verdict in GROUP_ORDER. A group with no
 *  claim is left out, and a claim nobody checked is not listed. */
export function groupClaims(claims: readonly VerifiedClaim[]): ClaimGroup[] {
  const checked = claims.filter((c) => c.results.length > 0);
  return GROUP_ORDER.map((verdict) => ({ verdict, claims: checked.filter((c) => claimVerdict(c) === verdict) })).filter(
    (group) => group.claims.length > 0
  );
}
