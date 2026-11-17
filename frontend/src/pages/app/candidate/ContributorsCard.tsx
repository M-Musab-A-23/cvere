import { Badge } from "../../../components/ui/Badge";
import { Card } from "./Card";
import { gaps, topContributors } from "./overview";
import type { Assessment, RankItem } from "./types";
import { formatWeight } from "../../../utils/weights";

type Props = { result: Assessment; rankItem: RankItem | undefined };

/** What carries the score and where evidence is missing. Missing evidence is neutral: only a
 *  must-have without evidence is marked, and as something to look at, not as a low score. */
export function ContributorsCard({ result, rankItem }: Props) {
  const top = topContributors(result, rankItem);
  const missing = gaps(result);
  return (
    <Card title="Top contributors and gaps">
      <div className="grid gap-ds-md sm:grid-cols-2">
        <div className="flex flex-col gap-2">
          <h3 className="text-label-m text-ink">Contributing most</h3>
          {top.length === 0 ? (
            <p className="m-0 text-body-s text-ink-muted">No dimension has a level yet.</p>
          ) : (
            <ul className="m-0 flex list-none flex-col gap-2 p-0" aria-label="Top contributors">
              {top.map((c) => (
                <li key={c.key} className="flex items-center justify-between gap-ds-xs text-body-s text-ink-secondary">
                  <span className="min-w-0">{c.name}</span>
                  <span className="shrink-0 text-label-s text-ink-muted">
                    Level {c.level} of 5 · weight {formatWeight(c.weight)}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
        <div className="flex flex-col gap-2">
          <h3 className="text-label-m text-ink">Without enough evidence</h3>
          {missing.length === 0 ? (
            <p className="m-0 text-body-s text-ink-muted">Every dimension has evidence.</p>
          ) : (
            <ul className="m-0 flex list-none flex-col gap-2 p-0" aria-label="Gaps">
              {missing.map((g) => (
                <li key={g.key} className="flex items-center justify-between gap-ds-xs text-body-s text-ink-secondary">
                  <span className="min-w-0">{g.name}</span>
                  {g.kind === "must_have" ? (
                    <Badge tone="warning" className="shrink-0">
                      Must-have gap
                    </Badge>
                  ) : (
                    <Badge tone="neutral" className="shrink-0">
                      Insufficient evidence
                    </Badge>
                  )}
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </Card>
  );
}
