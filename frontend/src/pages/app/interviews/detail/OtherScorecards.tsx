import { api } from "../../../../api.js";
import { PageError } from "../../../../components/app/PageError";
import { Badge } from "../../../../components/ui/Badge";
import { Callout } from "../../../../components/ui/Callout";
import { Skeleton } from "../../../../components/ui/Skeleton";
import useLoad from "../../../../utils/useLoad.js";
import { Card } from "../../candidate/Card";
import { RECOMMENDATION_LABELS, RECOMMENDATION_TONES } from "../shared/constants";
import type { Rating, Recommendation, ScorecardDimension } from "../shared/types";

type SubmittedCard = { id: number; interviewer: string; recommendation: Recommendation; ratings: Record<string, Rating>; summary?: string | null };

type Props = { bookingId: number; dimensions: readonly ScorecardDimension[]; visible: boolean; refreshKey?: string | null };

/** The other interviewers' scorecards. They are not even asked for until this interviewer has
 *  submitted their own, so nobody is swayed before they decide. */
export function OtherScorecards({ bookingId, dimensions, visible, refreshKey }: Props) {
  const { data, error, loading, retry } = useLoad<SubmittedCard[] | null>(
    () => (visible ? (api.bookingScorecards(bookingId) as Promise<SubmittedCard[]>) : Promise.resolve(null)),
    [bookingId, visible, refreshKey]
  );
  if (!visible) {
    return (
      <Callout tone="info" title="Other scorecards are hidden" role="note">
        The other interviewers&apos; scorecards stay hidden until you submit your own.
      </Callout>
    );
  }
  if (loading && !data) return <Skeleton className="h-24 w-full" />;
  if (!data) return <PageError title="The scorecards could not be loaded" message={error?.message} onRetry={retry} />;
  const names = Object.fromEntries(dimensions.map((d) => [d.key, d.name]));
  return (
    <Card title="Submitted scorecards">
      {data.length === 0 && <p className="m-0 text-body-s text-ink-muted">Nobody else has submitted yet.</p>}
      {data.map((c) => (
        <article key={c.id} aria-label={`Scorecard by ${c.interviewer}`} className="flex flex-col gap-1 border-b border-line-subtle pb-ds-sm last:border-b-0">
          <h3 className="flex flex-wrap items-center gap-2 text-label-m text-ink">
            {c.interviewer}
            <Badge tone={RECOMMENDATION_TONES[c.recommendation]}>{RECOMMENDATION_LABELS[c.recommendation]}</Badge>
          </h3>
          <ul className="m-0 list-disc flex flex-col gap-1 pl-5 text-body-s text-ink-secondary">
            {Object.entries(c.ratings).map(([key, r]) => (
              <li key={key}>
                {names[key] ?? key}: {r.level ?? "not assessed"}
                {r.notes ? ` · ${r.notes}` : ""}
              </li>
            ))}
          </ul>
          {c.summary && <p className="m-0 text-body-s text-ink">{c.summary}</p>}
        </article>
      ))}
    </Card>
  );
}
