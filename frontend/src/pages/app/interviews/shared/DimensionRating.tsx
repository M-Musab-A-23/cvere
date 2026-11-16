import { Textarea } from "../../../../components/ui/Textarea";
import { RadioOption } from "./RadioOption";
import type { Rating, ScorecardDimension } from "./types";

type Props = {
  dimension: ScorecardDimension;
  rating: Rating;
  disabled: boolean;
  onChange: (rating: Rating) => void;
};

/** One rubric dimension of the scorecard: a level against the anchors, or "not assessed", and notes. */
export function DimensionRating({ dimension: dim, rating, disabled, onChange }: Props) {
  const name = `level-${dim.key}`;
  return (
    <fieldset disabled={disabled} className="m-0 flex min-w-0 flex-col gap-ds-xs rounded-lg border border-line-subtle p-ds-md">
      <legend className="px-1 text-label-m text-ink">{dim.name}</legend>
      {dim.description && <p className="m-0 text-body-s text-ink-muted">{dim.description}</p>}
      <div role="radiogroup" aria-label={`${dim.name} level`} className="flex flex-col gap-2">
        {dim.anchors.map((a) => (
          <RadioOption
            key={a.level}
            name={name}
            checked={rating.level === a.level}
            onChange={() => onChange({ ...rating, level: a.level, not_assessed: false })}
            label={`${dim.name} level ${a.level}`}
            disabled={disabled}
          >
            <strong className="font-semibold">{a.level}</strong> <span className="text-ink-secondary">{a.description}</span>
          </RadioOption>
        ))}
        <RadioOption
          name={name}
          checked={Boolean(rating.not_assessed)}
          onChange={() => onChange({ ...rating, level: null, not_assessed: true })}
          label={`${dim.name} not assessed`}
          disabled={disabled}
        >
          Not assessed in this interview
        </RadioOption>
      </div>
      <Textarea
        label={`Notes on ${dim.name}`}
        rows={2}
        disabled={disabled}
        value={rating.notes ?? ""}
        onChange={(e) => onChange({ ...rating, notes: e.target.value })}
      />
    </fieldset>
  );
}
