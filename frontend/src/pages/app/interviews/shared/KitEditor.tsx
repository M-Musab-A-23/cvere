import { useState } from "react";
import { Button } from "../../../../components/ui/Button";
import { Callout } from "../../../../components/ui/Callout";
import { Input } from "../../../../components/ui/Input";
import { Select } from "../../../../components/ui/Select";
import { Textarea } from "../../../../components/ui/Textarea";
import { PURPOSES } from "./constants";
import type { Kit, KitDimension, KitQuestion } from "./types";

type Props = {
  kit: Kit;
  onSave: (dimensions: KitDimension[]) => Promise<unknown>;
  onCancel: () => void;
};

/** Edits the questions of a kit. Saving makes a new version; the old one is kept. */
export function KitEditor({ kit, onSave, onCancel }: Props) {
  const [dims, setDims] = useState<KitDimension[]>(() =>
    kit.dimensions.map((d) => ({ ...d, questions: d.questions.map((q) => ({ ...q })) }))
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const update = (di: number, qi: number, patch: Partial<KitQuestion>) =>
    setDims((all) =>
      all.map((d, i) => (i !== di ? d : { ...d, questions: d.questions.map((q, j) => (j === qi ? { ...q, ...patch } : q)) }))
    );
  const add = (di: number) =>
    setDims((all) =>
      all.map((d, i) =>
        i !== di
          ? d
          : { ...d, questions: [...d.questions, { id: `new-${Date.now()}`, text: "", purpose: "probe depth", strong_answer: "" }] }
      )
    );
  const remove = (di: number, qi: number) =>
    setDims((all) => all.map((d, i) => (i !== di ? d : { ...d, questions: d.questions.filter((_, j) => j !== qi) })));

  async function save() {
    setBusy(true);
    setError(null);
    try {
      await onSave(dims);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-ds-md">
      {dims.map((d, di) => (
        <fieldset key={d.key} className="m-0 flex min-w-0 flex-col gap-ds-sm rounded-lg border border-line-subtle p-ds-md">
          <legend className="px-1 text-label-m text-ink">{d.name}</legend>
          {d.questions.map((q, qi) => (
            <div key={q.id} className="flex flex-col gap-ds-xs border-b border-line-subtle pb-ds-sm last:border-b-0">
              <Textarea
                label={`Question ${qi + 1} of ${d.name}`}
                rows={2}
                value={q.text}
                onChange={(e) => update(di, qi, { text: e.target.value })}
              />
              <div className="grid gap-ds-sm md:grid-cols-2">
                <Select
                  label="Purpose"
                  value={q.purpose}
                  onChange={(e) => update(di, qi, { purpose: e.target.value })}
                  options={PURPOSES.map((p) => ({ value: p, label: p }))}
                />
                <Input
                  label="A strong answer shows"
                  value={q.strong_answer ?? ""}
                  onChange={(e) => update(di, qi, { strong_answer: e.target.value })}
                />
              </div>
              <div>
                <Button variant="ghost" icon="x" onClick={() => remove(di, qi)} aria-label={`Remove question ${qi + 1} of ${d.name}`}>
                  Remove
                </Button>
              </div>
            </div>
          ))}
          <div>
            <Button variant="secondary" icon="plus" onClick={() => add(di)}>
              Add a question
            </Button>
          </div>
        </fieldset>
      ))}
      {error && (
        <Callout tone="danger" title="The kit was not saved" role="alert">
          {error}
        </Callout>
      )}
      <div className="flex flex-wrap gap-ds-xs">
        <Button loading={busy} onClick={save}>
          Save as a new version
        </Button>
        <Button variant="ghost" onClick={onCancel} disabled={busy}>
          Cancel
        </Button>
      </div>
    </div>
  );
}
