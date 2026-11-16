import { Badge } from "../../../components/ui/Badge";
import { rankDisplay } from "../../recruiter/ranking/helpers.js";
import { BandBar } from "./BandBar";
import { Card } from "./Card";
import { Explanation } from "./Explanation";
import type { RankItem } from "./types";

type Props = { item: RankItem; all: readonly RankItem[] };

const STABILITY: Record<string, { tone: "success" | "warning" | "danger"; text: string }> = {
  stable: { tone: "success", text: "Stable" },
  moderate: { tone: "warning", text: "Moderately stable" },
  sensitive: { tone: "danger", text: "Sensitive to weights" },
};

/** "Why ranked here" (Figma "Candidate Assessment"): the rank, the score with its plausible range,
 *  how stable the rank is when the rubric weights change, and the lines that explain the position. */
export function WhyRankedCard({ item, all }: Props) {
  const place = rankDisplay(item, all as RankItem[]);
  const [low, high] = item.band;
  const stability = item.stability ? STABILITY[item.stability.label] : undefined;
  const above = item.rank > 1 ? item.rank - 1 : null;
  return (
    <Card
      title="Why ranked here"
      aside={
        <Badge tone="accent" noDot className="shrink-0">
          {place.tied ? `Tied ${place.text}` : `Rank ${place.text}`} of {all.length}
        </Badge>
      }
    >
      <BandBar fit={item.fit_adjusted} band={item.band} />
      <p className="m-0 text-body-s text-ink-secondary" data-testid="why-score">
        Score {Math.round(item.fit_adjusted)}, likely between {Math.round(low)} and {Math.round(high)}.
        {item.stability && (
          <>
            {" "}
            The rank moves between {item.stability.min_rank} and {item.stability.max_rank} when the rubric weights change.
          </>
        )}
      </p>
      {stability && (
        <p className="m-0">
          <Badge tone={stability.tone}>{stability.text}</Badge>
        </p>
      )}
      <Explanation item={item} rankAbove={above} />
    </Card>
  );
}
