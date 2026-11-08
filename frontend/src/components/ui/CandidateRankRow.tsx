import { Link } from "react-router-dom";
import { cn } from "../../utils/cn";
import { Badge, type BadgeTone } from "./Badge";

type Props = {
  /** Rank in the list, shown in mono. */
  rank: string;
  /** The blinded reference, for example "Candidate #0087". */
  candidate: string;
  /** Fit score from 0 to 100 and the uncertainty range around it. */
  fit: number;
  low: number;
  high: number;
  tier: { label: string; tone: BadgeTone };
  /** For example "tied 2–3". */
  note?: string;
  to?: string;
  className?: string;
};

const pct = (n: number) => `${Math.min(100, Math.max(0, n))}%`;

/** One ranked candidate. The band is the uncertainty range and the dot is the score. */
export function CandidateRankRow({ rank, candidate, fit, low, high, tier, note, to, className }: Props) {
  const body = (
    <>
      <span className="font-mono text-mono-s text-ink-subtle">{rank}</span>
      <span className="text-label-m text-ink">{candidate}</span>
      <span
        role="img"
        aria-label={`Fit ${fit}, range ${low} to ${high}`}
        className="relative hidden h-2 w-[150px] shrink-0 rounded-full bg-overlay sm:block"
      >
        <span
          className="absolute top-0 h-2 rounded-full bg-tint-accent-border"
          style={{ left: pct(low), width: pct(high - low) }}
        />
        <span
          className="absolute top-0 h-2 w-2 -translate-x-1/2 rounded-full bg-accent"
          style={{ left: pct(fit) }}
        />
      </span>
      <span className="text-label-m text-ink">{fit}</span>
      <Badge tone={tier.tone}>{tier.label}</Badge>
      {note && <span className="text-label-s text-ink-muted">{note}</span>}
    </>
  );
  const classes = cn("glass-card flex min-h-[60px] flex-wrap items-center gap-ds-md px-5 py-[14px] no-underline", className);
  return to ? (
    <Link to={to} className={cn(classes, "focus-ring")}>
      {body}
    </Link>
  ) : (
    <div className={classes}>{body}</div>
  );
}
