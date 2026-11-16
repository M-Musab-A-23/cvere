import { Badge, type BadgeTone } from "../../../components/ui/Badge";
import { Icon } from "../../../components/ui/Icon";
import { FLAG_LABELS, FLAG_SHORT, TIERS } from "./helpers";
import type { Card } from "./types";

// Missing evidence is never shown as negative: Insufficient evidence is neutral. Only an unlikely
// match is red.
export const TIER_TONES: Record<string, BadgeTone> = {
  strong_match: "info",
  possible_match: "accent",
  insufficient_evidence: "neutral",
  unlikely_match: "danger",
};

type Props = {
  card: Pick<Card, "tier" | "flags" | "suggested">;
  /** Where a decision or interview stands, for example "Scheduled". */
  subLabel?: string;
  /** The sub-label is green once the interview has happened. */
  subTone?: BadgeTone;
};

/** The badges of a board card: the match tier, the system's suggestion, the stage detail and the
 *  flags. They wrap onto new lines, so a narrow card never overflows. */
export function CardBadges({ card, subLabel, subTone = "info" }: Props) {
  return (
    <div className="flex flex-wrap items-center gap-[6px]">
      {card.tier ? (
        <Badge tone={TIER_TONES[card.tier] ?? "neutral"}>{TIERS[card.tier] ?? card.tier}</Badge>
      ) : (
        <Badge tone="neutral">Not assessed</Badge>
      )}
      {card.suggested && <Badge tone="accent">Suggested</Badge>}
      {subLabel && <Badge tone={subTone}>{subLabel}</Badge>}
      {card.flags.map((flag) => (
        <Badge key={flag} tone="warning" noDot>
          <span title={FLAG_LABELS[flag] ?? flag} aria-label={FLAG_LABELS[flag] ?? flag} className="inline-flex items-center gap-1">
            <Icon name="flag" size={16} />
            {FLAG_SHORT[flag] ?? flag}
          </span>
        </Badge>
      ))}
    </div>
  );
}
