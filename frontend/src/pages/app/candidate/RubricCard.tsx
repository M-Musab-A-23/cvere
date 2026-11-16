import { Card } from "./Card";
import { DimensionRow } from "./DimensionRow";
import { MODE_LABELS } from "./constants";
import type { Assessment } from "./types";

/** "Rubric scores" (Figma "Candidate Assessment"): the fit and the coverage at the top right, the
 *  rubric version and how it was scored, then one row per dimension. */
export function RubricCard({ result }: { result: Assessment }) {
  const mode = result.mode ? (MODE_LABELS[result.mode] ?? result.mode) : null;
  const subtitle = [`Rubric v${result.rubric_version}`, mode, "every level cites its claims"].filter(Boolean).join(" · ");
  const fit = result.fit_adjusted;
  return (
    <Card
      title="Rubric scores"
      subtitle={subtitle}
      aside={
        <p className="m-0 flex shrink-0 flex-col items-end">
          <span className="text-h2 text-ink" data-testid="rubric-fit">
            {fit == null ? "–" : Math.round(fit)}
          </span>
          <span className="text-label-s text-ink-muted">fit · coverage {Math.round((result.coverage ?? 0) * 100)}%</span>
        </p>
      }
    >
      <ul className="m-0 flex list-none flex-col p-0" aria-label="Dimensions">
        {result.dimensions.map((dimension) => (
          <DimensionRow key={dimension.dimension_key} dimension={dimension} />
        ))}
      </ul>
      {result.notes.length > 0 && (
        <details className="text-label-s text-ink-muted">
          <summary className="focus-ring cursor-pointer rounded-sm">Assessment notes ({result.notes.length})</summary>
          <ul className="m-0 mt-2 list-disc pl-5">
            {result.notes.map((note) => (
              <li key={note}>{note}</li>
            ))}
          </ul>
        </details>
      )}
    </Card>
  );
}
