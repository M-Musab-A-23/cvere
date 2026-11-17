import { useEffect, useMemo, useState } from "react";
import { Button } from "../../../../components/ui/Button";
import { Callout } from "../../../../components/ui/Callout";
import { DimensionEditor } from "./DimensionEditor";
import { formatPercentTotal } from "../../../../utils/weights";
import { newRow, rowChanges, toPayload, toRows, weightTotal, type Row, type Rubric } from "./rubricRows";

type Props = {
  rubric: Rubric;
  readOnly?: boolean;
  onSave: (payload: ReturnType<typeof toPayload>) => void;
  saving?: boolean;
};

/** The dimensions of a rubric, each editable, with the live weight total. Read-only for an approved
 *  version. Edits are marked against the saved version until they are saved. Weights are edited in
 *  percent; the server scales them to a total of 100% when it saves, so any positive total can be
 *  saved. */
export function RubricEditor({ rubric, readOnly = false, onSave, saving = false }: Props) {
  const saved = useMemo(() => toRows(rubric.dimensions), [rubric.dimensions]);
  const [rows, setRows] = useState<Row[]>(saved);
  const [dirty, setDirty] = useState(false);

  useEffect(() => {
    setRows(saved);
    setDirty(false);
  }, [rubric.id, saved]);

  const total = weightTotal(rows);
  const change = (index: number, patch: Partial<Row>) => {
    setRows((rs) => rs.map((r, i) => (i === index ? { ...r, ...patch } : r)));
    setDirty(true);
  };
  const remove = (index: number) => {
    setRows((rs) => rs.filter((_, i) => i !== index));
    setDirty(true);
  };
  const add = () => {
    setRows((rs) => [...rs, newRow()]);
    setDirty(true);
  };
  const byKey = new Map(saved.map((r) => [r.key, r]));

  return (
    <div className="flex flex-col gap-ds-md">
      {rubric.warnings && rubric.warnings.length > 0 && (
        <Callout tone="warning" title="Review these warnings before approving">
          <ul className="m-0 list-disc pl-5">
            {rubric.warnings.map((w) => (
              <li key={w}>{w}</li>
            ))}
          </ul>
        </Callout>
      )}
      {rows.map((row, i) => (
        <DimensionEditor
          key={i}
          index={i}
          row={row}
          readOnly={readOnly}
          changes={readOnly ? [] : rowChanges(row, row.key ? byKey.get(row.key) : undefined)}
          onChange={(patch) => change(i, patch)}
          onRemove={() => remove(i)}
        />
      ))}
      <p className="m-0 text-body-s text-ink" data-testid="weight-total" aria-live="polite">
        Weight total: <strong className="tabular-nums">{formatPercentTotal(total)}</strong>
        {!readOnly && <span className="text-ink-muted"> (scaled to 100% when you save)</span>}
      </p>
      {!readOnly && total <= 0 && rows.length > 0 && (
        <Callout tone="warning" title="Give at least one dimension a weight">
          The weights are shared out in proportion, so a total of 0% cannot be saved.
        </Callout>
      )}
      {!readOnly && (
        <div className="flex flex-wrap gap-ds-xs">
          <Button variant="secondary" icon="plus" onClick={add}>
            Add dimension
          </Button>
          <Button onClick={() => onSave(toPayload(rows, rubric.notes ?? []))} loading={saving} disabled={!dirty || rows.length === 0 || total <= 0}>
            Save changes
          </Button>
        </div>
      )}
    </div>
  );
}
