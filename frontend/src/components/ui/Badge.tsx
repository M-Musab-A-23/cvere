import type { ReactNode } from "react";
import { cn } from "../../utils/cn";

export type BadgeTone = "success" | "info" | "neutral" | "danger" | "warning" | "accent";

// Tint background and border come from the tokens; text and dot take the status colour. Neutral
// is for Unverifiable and Insufficient evidence: missing evidence is never shown as negative.
const tones: Record<BadgeTone, string> = {
  success: "bg-tint-success-bg border-tint-success-border text-status-success",
  info: "bg-tint-info-bg border-tint-info-border text-status-info",
  neutral: "bg-tint-neutral-bg border-tint-neutral-border text-ink-muted",
  danger: "bg-tint-danger-bg border-tint-danger-border text-status-danger",
  warning: "bg-tint-warning-bg border-tint-warning-border text-status-warning",
  accent: "bg-tint-accent-bg border-tint-accent-border text-accent",
};

type Props = {
  tone?: BadgeTone;
  children: ReactNode;
  /** Hide the leading dot. */
  noDot?: boolean;
  className?: string;
};

export function Badge({ tone = "neutral", children, noDot = false, className }: Props) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-[6px] whitespace-nowrap rounded-full border px-[10px] py-1 text-label-s",
        tones[tone],
        className
      )}
    >
      {!noDot && <span aria-hidden="true" className="h-[6px] w-[6px] shrink-0 rounded-full bg-current" />}
      {children}
    </span>
  );
}

/** Evidence verdicts as the backend names them, mapped to a badge tone and label. */
export type Verdict = "supported" | "partly_supported" | "contradicted" | "unverifiable" | "unchecked";

const verdicts: Record<Verdict, { tone: BadgeTone; label: string }> = {
  supported: { tone: "success", label: "Supported" },
  partly_supported: { tone: "info", label: "Partly supported" },
  contradicted: { tone: "danger", label: "Contradicted" },
  unverifiable: { tone: "neutral", label: "Unverifiable" },
  unchecked: { tone: "neutral", label: "Unchecked" },
};

export function VerdictBadge({ verdict, className }: { verdict: Verdict; className?: string }) {
  const v = verdicts[verdict];
  return (
    <Badge tone={v.tone} className={className}>
      {v.label}
    </Badge>
  );
}
