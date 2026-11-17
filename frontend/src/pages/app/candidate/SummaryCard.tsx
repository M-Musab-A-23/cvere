import type { ReactNode } from "react";
import { Badge } from "../../../components/ui/Badge";
import { formatDate } from "../../../utils/format.js";
import { TIER_TONES } from "../board/CardBadges";
import { TIERS } from "../board/helpers";
import { BandBar } from "./BandBar";
import { Card } from "./Card";
import { stageLabel, stageTone } from "../../../utils/stages";
import { MODE_LABELS } from "./constants";
import type { Assessment, RankItem } from "./types";

type Props = {
  result: Assessment;
  rankItem: RankItem | undefined;
  tier: string | null | undefined;
  stage: string | undefined;
  /** When the application was received. */
  appliedAt: string | null | undefined;
};

function Stat({ label, children, testId }: { label: string; children: ReactNode; testId?: string }) {
  return (
    <div className="flex min-w-0 flex-col gap-1">
      <dt className="text-label-s text-ink-muted">{label}</dt>
      <dd className="m-0 text-label-m text-ink" data-testid={testId}>
        {children}
      </dd>
    </div>
  );
}

/** The numbers behind a candidate: adjusted fit with its plausible range, overall fit, coverage,
 *  the rubric and how it was scored, the tier, the stage and the day the application came in. */
export function SummaryCard({ result, rankItem, tier, stage, appliedAt }: Props) {
  const adjusted = result.fit_adjusted;
  const overall = result.overall_fit;
  const mode = result.mode ? (MODE_LABELS[result.mode] ?? result.mode) : "–";
  return (
    <Card title="Summary" subtitle={`Rubric v${result.rubric_version} · ${mode}`}>
      <div className="flex flex-col gap-2">
        <p className="m-0 flex items-baseline gap-2">
          <span className="text-h2 text-ink" data-testid="fit-adjusted">
            {adjusted == null ? "–" : `${Math.round(adjusted)} / 100`}
          </span>
          <span className="text-label-s text-ink-muted">fit, adjusted</span>
        </p>
        {rankItem && <BandBar fit={rankItem.fit_adjusted} band={rankItem.band} />}
      </div>
      <dl className="m-0 grid grid-cols-2 gap-x-ds-md gap-y-ds-sm sm:grid-cols-3">
        <Stat label="Overall fit">{overall == null ? "–" : `${overall.toFixed(1)} / 5`}</Stat>
        <Stat label="Coverage">{Math.round((result.coverage ?? 0) * 100)}%</Stat>
        <Stat label="Scoring mode" testId="mode">
          {mode}
        </Stat>
        <Stat label="Tier">{tier ? <Badge tone={TIER_TONES[tier] ?? "neutral"}>{TIERS[tier] ?? tier}</Badge> : "–"}</Stat>
        <Stat label="Stage">
          {stage ? <Badge tone={stageTone(stage)}>{stageLabel(stage)}</Badge> : "–"}
        </Stat>
        <Stat label="Applied">{formatDate(appliedAt) || "–"}</Stat>
      </dl>
      <p className="m-0 text-label-s text-ink-muted">
        Adjusted fit counts a dimension without evidence as 0, so it rewards evidence. Overall fit is the weighted mean of the scored
        dimensions only: with low coverage, read it with that in mind.
      </p>
    </Card>
  );
}
