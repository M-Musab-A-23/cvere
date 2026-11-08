import { cn } from "../../utils/cn";
import { VerdictBadge, type Verdict } from "./Badge";
import { Icon, type IconName } from "./Icon";

type Props = {
  /** The thing that was checked, for example a repository URL or a DOI. Shown in mono. */
  source: string;
  /** What the check found, for example "Owner · 214 commits · checked 2 min ago". */
  detail: string;
  verdict: Verdict;
  icon?: IconName;
  /** Opens the source in a new tab when it is a web address. */
  href?: string;
  className?: string;
};

/** One verifier result. Unverifiable is neutral, never negative. */
export function EvidenceItem({ source, detail, verdict, icon = "code", href, className }: Props) {
  return (
    <div className={cn("glass-card flex min-h-[60px] items-center gap-ds-sm px-5 py-ds-sm", className)}>
      <span className="flex shrink-0 rounded-[10px] bg-overlay p-2 text-ink-secondary">
        <Icon name={icon} size={16} />
      </span>
      <div className="flex min-w-0 flex-1 flex-col gap-[2px]">
        {href ? (
          <a
            href={href}
            target="_blank"
            rel="noreferrer noopener"
            className="focus-ring truncate rounded-sm font-mono text-mono-s text-ink no-underline hover:underline"
          >
            {source}
            <span className="sr-only"> (opens in a new tab)</span>
          </a>
        ) : (
          <p className="truncate font-mono text-mono-s text-ink">{source}</p>
        )}
        <p className="truncate text-label-s text-ink-muted">{detail}</p>
      </div>
      <VerdictBadge verdict={verdict} />
    </div>
  );
}
