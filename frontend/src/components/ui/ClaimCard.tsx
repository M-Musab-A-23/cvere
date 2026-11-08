import { cn } from "../../utils/cn";
import { VerdictBadge, type Verdict } from "./Badge";

type Props = {
  /** The claim as extracted from the CV. */
  claim: string;
  /** Stable claim identifier such as EXP-0 or PROJ-1, cited by rubric scores. */
  claimId: string;
  verdict: Verdict;
  className?: string;
};

/** One extracted claim with its evidence verdict. */
export function ClaimCard({ claim, claimId, verdict, className }: Props) {
  return (
    <article className={cn("glass-card flex flex-col gap-ds-xs p-ds-md !rounded-lg", className)}>
      <header className="flex items-center justify-between gap-ds-xs">
        <span className="font-mono text-overline text-ink-subtle">{claimId}</span>
        <VerdictBadge verdict={verdict} />
      </header>
      <p className="text-body-s text-ink-secondary">{claim}</p>
    </article>
  );
}
