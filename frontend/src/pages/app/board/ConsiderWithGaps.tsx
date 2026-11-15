import { Link } from "react-router-dom";
import { Badge } from "../../../components/ui/Badge";
import { Callout } from "../../../components/ui/Callout";
import type { Card } from "./types";

/** Candidates with a must-have gap are never suggested. When the suggestions do not reach the
 *  shortlist target, the ranking lists them here instead, each with the gap named. Shown below the
 *  lanes, and only when there is one. */
export function ConsiderWithGaps({ cards }: { cards: readonly Card[] }) {
  const group = cards.filter((c) => c.consider_with_gaps);
  if (group.length === 0) return null;
  return (
    <section aria-label="Consider, with gaps">
      <Callout tone="warning" title="Consider, with gaps">
        <p>
          The suggestions do not reach the shortlist target. These candidates are possible matches but have a must-have gap, so
          they are not suggested automatically.
        </p>
        <ul className="m-0 mt-ds-xs flex list-none flex-col gap-ds-xs p-0">
          {group.map((card) => (
            <li key={card.application_id} className="flex flex-wrap items-center gap-ds-xs">
              <Link to={`/app/applications/${card.application_id}`} className="focus-ring rounded-sm font-mono text-mono-s text-ink">
                {card.label}
              </Link>
              <Badge tone="warning" noDot>
                Must-have gap: {card.gaps.join(", ")}
              </Badge>
            </li>
          ))}
        </ul>
      </Callout>
    </section>
  );
}
