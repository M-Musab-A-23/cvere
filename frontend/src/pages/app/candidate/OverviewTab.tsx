import { ChecksCard } from "./ChecksCard";
import { ContributorsCard } from "./ContributorsCard";
import { FlagList } from "./FlagList";
import { SummaryCard } from "./SummaryCard";
import type { Application, Assessment, RankItem } from "./types";
import { useVerificationData } from "./useVerificationData";

type Props = {
  applicationId: string;
  application: Application | null | undefined;
  result: Assessment | null | undefined;
  rankItem: RankItem | undefined;
  tier: string | null | undefined;
  stage: string | undefined;
  parsed: boolean;
};

/** The first thing staff see: the summary, what carries the score and what is missing, the flags
 *  to look at and how the evidence checks came out. */
export function OverviewTab({ applicationId, application, result, rankItem, tier, stage, parsed }: Props) {
  const verification = useVerificationData(applicationId, parsed);
  if (!result || result.dimensions.length === 0) {
    return <p className="m-0 text-body-s text-ink-muted">There are no scores to summarise yet.</p>;
  }
  return (
    <div className="flex flex-col gap-ds-md">
      <SummaryCard result={result} rankItem={rankItem} tier={tier} stage={stage} appliedAt={application?.created_at} />
      <FlagList flags={result.flags} />
      <ContributorsCard result={result} rankItem={rankItem} />
      <ChecksCard applicationId={applicationId} verification={verification.data} />
    </div>
  );
}
