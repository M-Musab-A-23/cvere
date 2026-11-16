import { Badge } from "../../../components/ui/Badge";
import { TIER_TONES } from "../board/CardBadges";
import { TIERS } from "../board/helpers";
import { STAGE_LABELS, STAGE_TONES } from "./constants";

type Props = {
  /** The blinded code, or the name once a person has revealed it. */
  heading: string;
  stage: string | undefined;
  tier: string | null | undefined;
  suggested: boolean;
};

/** The heading and its badges: the stage, the match tier and the system's suggestion. The tier is
 *  neutral when evidence is insufficient: missing evidence is never shown as negative. */
export function CandidateTitle({ heading, stage, tier, suggested }: Props) {
  return (
    <div className="flex flex-wrap items-center gap-ds-xs">
      <h1 className="min-w-0 break-words text-h2 text-ink">{heading}</h1>
      {tier && <Badge tone={TIER_TONES[tier] ?? "neutral"}>{TIERS[tier] ?? tier}</Badge>}
      {stage && <Badge tone={STAGE_TONES[stage] ?? "neutral"}>{STAGE_LABELS[stage] ?? stage}</Badge>}
      {suggested && <Badge tone="accent">Suggested</Badge>}
    </div>
  );
}
