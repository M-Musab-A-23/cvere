import type { IconName } from "../../../components/ui/Icon";
import type { VerificationData, Verdict } from "./types";
import { verifierIcon, verifierLabel } from "./verifiers";

export type CheckedItem = {
  claimId: string;
  /** The page that was checked, without its scheme, or the claim itself when no page was named. */
  source: string;
  /** A web address a person can open, only when the check named one. */
  href?: string;
  detail: string;
  verdict: Verdict;
  icon: IconName;
};

const isWeb = (url: string) => /^https?:\/\//i.test(url);

/** One item per claim that has a recorded check, for the "Evidence checked" summary. The verdict is
 *  the claim's merged verdict, or the first check's when the claim has none yet. */
export function checkedItems(verification: Pick<VerificationData, "claims"> | null | undefined): CheckedItem[] {
  return (verification?.claims ?? [])
    .filter((claim) => claim.results.length > 0)
    .map((claim) => {
      const first = claim.results[0];
      const url = claim.results.flatMap((r) => r.evidence ?? []).find((e) => e.url)?.url;
      return {
        claimId: claim.claim_id,
        source: url ? url.replace(/^https?:\/\//i, "").replace(/\/$/, "") : claim.text,
        href: url && isWeb(url) ? url : undefined,
        detail: `${verifierLabel(first.verifier)}: ${first.reason}`,
        verdict: claim.verdict ?? first.verdict,
        icon: verifierIcon(first.verifier),
      };
    });
}

/** True when any claim or check could not be verified. That is shown as neutral, with a note that it
 *  is not a mark against the candidate. */
export function hasUnverifiable(verification: Pick<VerificationData, "claims" | "counts"> | null | undefined): boolean {
  if (!verification) return false;
  if ((verification.counts?.unverifiable ?? 0) > 0) return true;
  return verification.claims.some((c) => c.verdict === "unverifiable" || c.results.some((r) => r.verdict === "unverifiable"));
}
