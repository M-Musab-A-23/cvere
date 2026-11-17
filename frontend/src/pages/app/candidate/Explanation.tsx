import { Badge } from "../../../components/ui/Badge";
import type { RankItem } from "./types";
import { formatWeight } from "../../../utils/weights";

function Group({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-1">
      <h3 className="text-label-m text-ink">{title}</h3>
      {children}
    </div>
  );
}

const LIST = "m-0 flex list-none flex-col gap-1 p-0 text-body-s text-ink-secondary";

/** Why a candidate sits where they do: the dimensions that carry the score, what separates them from
 *  the candidate ranked above, and the flags and coverage. The lines come from the ranking. */
export function Explanation({ item, rankAbove }: { item: RankItem; rankAbove: number | null }) {
  const e = item.explanation;
  return (
    <div className="flex flex-col gap-ds-sm">
      <Group title="Top contributors">
        <ul className={LIST}>
          {e.top_contributors.map((c) => (
            <li key={c.key}>
              {c.name}: level {c.level} (weight {formatWeight(c.weight)})
            </li>
          ))}
        </ul>
      </Group>
      <Group title={rankAbove ? `What separates them from rank ${rankAbove}` : "Separating dimensions"}>
        {e.separating_dimensions.length === 0 ? (
          <p className="m-0 text-body-s text-ink-muted">{rankAbove ? "No difference in levels." : "Nobody ranked above."}</p>
        ) : (
          <ul className={LIST}>
            {e.separating_dimensions.map((s) => (
              <li key={s.key}>
                {s.name}: level {s.level ?? "none"} here, {s.level_above ?? "none"} above
              </li>
            ))}
          </ul>
        )}
      </Group>
      <Group title="Flags and coverage">
        <ul className={LIST}>
          <li>Coverage {Math.round(e.coverage * 100)}% of rubric weight</li>
          {e.must_have_gaps.map((f, i) => (
            <li key={`g${i}`}>{f.detail}</li>
          ))}
          {e.contradicted_claims.map((f, i) => (
            <li key={`c${i}`}>
              {f.detail} (claim {f.claim_id})
            </li>
          ))}
          {(e.ownership_checks ?? []).map((f, i) => (
            <li key={`o${i}`} className="flex flex-wrap items-center gap-2">
              <Badge tone="warning" noDot>
                Check with candidate
              </Badge>
              <span>
                {f.detail} (claim {f.claim_id})
              </span>
            </li>
          ))}
          {item.suggestion_reasons.map((r) => (
            <li key={r}>{r}</li>
          ))}
        </ul>
      </Group>
    </div>
  );
}
