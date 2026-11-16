import { VerdictBadge } from "../../../components/ui/Badge";
import { TextLink } from "../../../components/ui/Button";
import { Card } from "./Card";
import type { VerificationData } from "./types";

type Props = { applicationId: string; verification: VerificationData | null | undefined };

/** How many claims were checked against outside sources, and how they came out, with a link to
 *  the Verification tab. Unverifiable is neutral: a page that could not be reached says nothing
 *  against the candidate. */
export function ChecksCard({ applicationId, verification }: Props) {
  if (!verification) return null;
  const href = `/app/candidates/${applicationId}?tab=verification`;
  if (verification.status === "none") {
    return (
      <Card title="Evidence checks">
        <p className="m-0 text-body-s text-ink-muted">Verification has not run yet.</p>
        <TextLink to={href}>Open verification</TextLink>
      </Card>
    );
  }
  const c = verification.counts ?? {};
  return (
    <Card title="Evidence checks" subtitle={verification.mode ? `Mode: ${verification.mode}` : undefined}>
      <p className="m-0 text-body-s text-ink-secondary" data-testid="verification-overview">
        {c.checks ?? 0} checks: {c.supported ?? 0} supported, {c.partly_supported ?? 0} partly supported, {c.contradicted ?? 0}{" "}
        contradicted, {c.unverifiable ?? 0} unverifiable.
        {(c.externally_supported ?? 0) > 0 && <> {c.externally_supported} confirmed by an outside source.</>}
      </p>
      <div className="flex flex-wrap gap-2" aria-hidden="true">
        <VerdictBadge verdict="supported" />
        <VerdictBadge verdict="partly_supported" />
        <VerdictBadge verdict="unverifiable" />
        <VerdictBadge verdict="contradicted" />
      </div>
      <TextLink to={href}>Open verification</TextLink>
    </Card>
  );
}
