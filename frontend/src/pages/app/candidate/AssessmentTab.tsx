import { Callout } from "../../../components/ui/Callout";
import { EvidenceSummary } from "./EvidenceSummary";
import { RubricCard } from "./RubricCard";
import { WhyRankedCard } from "./WhyRankedCard";
import { hasUnverifiable } from "./checkedItems";
import type { Assessment, RankItem } from "./types";
import { useVerificationData } from "./useVerificationData";

type Props = {
  applicationId: string;
  result: Assessment | null | undefined;
  /** Staff only: the candidate in the job's ranking, and the whole ranking for the tie text. */
  rankItem: RankItem | undefined;
  ranking: readonly RankItem[];
  parsed: boolean;
};

/** The rubric scores on the left; on the right why the candidate is ranked where they are and which
 *  evidence was checked (Figma "Candidate Assessment"). */
export function AssessmentTab({ applicationId, result, rankItem, ranking, parsed }: Props) {
  const verification = useVerificationData(applicationId, parsed);
  if (!result || result.dimensions.length === 0) {
    return <p className="m-0 text-body-s text-ink-muted">There are no scores yet.</p>;
  }
  return (
    <div className="grid gap-ds-md lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)] lg:items-start">
      <RubricCard result={result} />
      <div className="flex min-w-0 flex-col gap-ds-md">
        {rankItem && <WhyRankedCard item={rankItem} all={ranking} />}
        <EvidenceSummary applicationId={applicationId} verification={parsed ? verification.data : null} />
        {hasUnverifiable(verification.data) && (
          <Callout tone="info" title="Unverifiable is not negative">
            A page that could not be reached, or a claim that could not be checked, is not evidence against the candidate. It only means the
            claim is not confirmed.
          </Callout>
        )}
      </div>
    </div>
  );
}
