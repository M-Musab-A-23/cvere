import { Badge } from "../../../../components/ui/Badge";
import { Button } from "../../../../components/ui/Button";
import { Checkbox } from "../../../../components/ui/Checkbox";
import { Input } from "../../../../components/ui/Input";
import { Textarea } from "../../../../components/ui/Textarea";
import { Toggle } from "../../../../components/ui/Toggle";
import { EVIDENCE_SOURCES, evidenceSourceLabel } from "../../../../utils/evidenceSources";
import { LEVELS, toggle, type Row, type RowChange } from "./rubricRows";

type Props = {
  index: number;
  row: Row;
  readOnly: boolean;
  /** How the row differs from the saved version; shown until it is saved. */
  changes: RowChange[] | "new";
  onChange: (patch: Partial<Row>) => void;
  onRemove: () => void;
};

/** One rubric dimension: name, description, weight, must-have, evidence sources and the level
 *  descriptions 1 to 5. */
export function DimensionEditor({ index, row, readOnly, changes, onChange, onRemove }: Props) {
  const n = index + 1;
  const setAnchor = (level: number, text: string) => onChange({ anchors: row.anchors.map((a, i) => (i === level - 1 ? text : a)) });
  return (
    <fieldset className="m-0 flex min-w-0 flex-col gap-ds-sm rounded-lg border border-line-subtle p-ds-md">
      <legend className="flex flex-wrap items-center gap-2 px-1 text-label-m text-ink">
        <span>{row.name || `Dimension ${n}`}</span>
        {changes === "new" && <Badge tone="info">New</Badge>}
        {changes !== "new" && changes.length > 0 && <Badge tone="info">Edited: {changes.join(", ")}</Badge>}
      </legend>
      <div className="grid gap-ds-sm md:grid-cols-[minmax(0,1fr)_140px]">
        <Input label={`Dimension ${n} name`} value={row.name} readOnly={readOnly} onChange={(e) => onChange({ name: e.target.value })} />
        <Input
          label={`Dimension ${n} weight (%)`}
          type="number"
          min="0"
          step="any"
          inputMode="decimal"
          value={row.weight}
          readOnly={readOnly}
          onChange={(e) => onChange({ weight: e.target.value })}
          className="tabular-nums"
          trailing={
            <span aria-hidden="true" className="pl-1 text-body-s text-ink-muted">
              %
            </span>
          }
        />
      </div>
      <Textarea
        label={`Dimension ${n} description`}
        rows={2}
        value={row.description}
        readOnly={readOnly}
        onChange={(e) => onChange({ description: e.target.value })}
      />
      <Toggle label={`Dimension ${n} must have`} checked={row.must_have} disabled={readOnly} onChange={(must_have) => onChange({ must_have })} />
      <fieldset className="m-0 flex min-w-0 flex-col gap-1 border-0 p-0">
        <legend className="mb-1 p-0 text-label-s text-ink-muted">Evidence sources</legend>
        <div className="flex flex-wrap gap-x-ds-md gap-y-1">
          {EVIDENCE_SOURCES.map((source) => (
            <Checkbox
              key={source}
              label={evidenceSourceLabel(source)}
              aria-label={`Dimension ${n} evidence from ${evidenceSourceLabel(source)}`}
              checked={row.evidence_sources.includes(source)}
              disabled={readOnly}
              onChange={() => onChange({ evidence_sources: toggle(row.evidence_sources, source) })}
            />
          ))}
        </div>
      </fieldset>
      <details className="rounded-lg border border-line-subtle">
        <summary className="focus-ring cursor-pointer rounded-lg px-ds-sm py-2 text-label-m text-ink">Level descriptions 1 to 5</summary>
        <div className="flex flex-col gap-ds-xs border-t border-line-subtle p-ds-sm">
          {LEVELS.map((level) => (
            <Textarea
              key={level}
              label={`Dimension ${n} level ${level}`}
              rows={2}
              value={row.anchors[level - 1]}
              readOnly={readOnly}
              onChange={(e) => setAnchor(level, e.target.value)}
            />
          ))}
        </div>
      </details>
      {!readOnly && (
        <div>
          <Button variant="ghost" icon="x" onClick={onRemove} aria-label={`Remove dimension ${n}`}>
            Remove
          </Button>
        </div>
      )}
    </fieldset>
  );
}
