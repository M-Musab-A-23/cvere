import type { VerifiedClaim } from "../types";

/** One claim from the CV: its ID in mono and its text. */
export function ClaimRow({ claim }: { claim: Pick<VerifiedClaim, "claim_id" | "text"> }) {
  return (
    <li data-claim className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
      <span className="font-mono text-mono-s text-ink-muted">{claim.claim_id.toUpperCase()}</span>
      <span className="min-w-0 flex-1 text-body-s text-ink">{claim.text}</span>
    </li>
  );
}
