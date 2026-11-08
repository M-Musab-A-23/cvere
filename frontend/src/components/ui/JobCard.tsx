import { Link } from "react-router-dom";
import { cn } from "../../utils/cn";
import { Badge } from "./Badge";
import { Icon } from "./Icon";

type Props = {
  title: string;
  summary: string;
  /** Link target for the whole card. */
  to: string;
  status?: string;
  /** For example "Closes 30 Nov". */
  closing?: string;
  team?: string;
  workType?: string;
  linkLabel?: string;
  className?: string;
};

/** A careers listing. The whole card is the link. */
export function JobCard({
  title,
  summary,
  to,
  status = "Open",
  closing,
  team,
  workType,
  linkLabel = "See what we assess",
  className,
}: Props) {
  return (
    <Link
      to={to}
      className={cn("glass-card focus-ring group flex flex-col gap-ds-sm p-5 text-left no-underline", className)}
    >
      <span className="flex flex-wrap gap-2">
        <Badge tone="accent">{status}</Badge>
        {closing && <Badge tone="neutral">{closing}</Badge>}
      </span>
      <h3 className="text-h4 text-ink">{title}</h3>
      {(team || workType) && (
        <span className="flex flex-wrap gap-[14px] text-label-s text-ink-muted">
          {team && (
            <span className="inline-flex items-center gap-[6px]">
              <Icon name="briefcase" size={14} />
              {team}
            </span>
          )}
          {workType && (
            <span className="inline-flex items-center gap-[6px]">
              <Icon name="clock" size={14} />
              {workType}
            </span>
          )}
        </span>
      )}
      <p className="text-body-s text-ink-secondary">{summary}</p>
      <span className="mt-auto inline-flex items-center gap-[6px] text-label-m text-accent">
        {linkLabel}
        <Icon name="arrow-right" size={16} />
      </span>
    </Link>
  );
}
