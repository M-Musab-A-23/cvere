import { useState, type FormEvent } from "react";
import { api } from "../../../../api.js";
import { Button } from "../../../../components/ui/Button";
import { Callout } from "../../../../components/ui/Callout";
import { Checkbox } from "../../../../components/ui/Checkbox";
import { Input } from "../../../../components/ui/Input";
import { Select } from "../../../../components/ui/Select";
import { DEFAULT_ZONE, browserZone } from "../../../../utils/time.js";
import { slotProblem, type ExistingSlot, type SlotForm as Form } from "./slotRules";

export type MyStage = { id: number; name: string; duration_minutes: number; job_title: string };

type Props = {
  stages: readonly MyStage[];
  /** The slots already published, to refuse an overlap before it is sent. */
  existing: readonly ExistingSlot[];
  onPublished: (count: number) => void;
  /** For tests: the moment that counts as now. */
  now?: () => number;
};

/** Publish a window of availability for one stage, whole or cut into back-to-back slots. Past times
 *  and overlaps are refused here with a reason; the server checks again. */
export function SlotForm({ stages, existing, onPublished, now = Date.now }: Props) {
  const zones = [...new Set([DEFAULT_ZONE, browserZone() as string])];
  const [form, setForm] = useState<Form>({
    stage_id: stages[0] ? String(stages[0].id) : "",
    date: "",
    start: "10:00",
    end: "11:00",
    time_zone: DEFAULT_ZONE,
    split: false,
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [tried, setTried] = useState(false);
  const set = (patch: Partial<Form>) => setForm((f) => ({ ...f, ...patch }));
  const problem = slotProblem(form, existing, now());

  async function submit(event: FormEvent) {
    event.preventDefault();
    setTried(true);
    if (problem) return;
    setBusy(true);
    setError(null);
    try {
      const made = (await api.publishSlots({
        stage_id: Number(form.stage_id),
        start: `${form.date}T${form.start}`,
        end: `${form.date}T${form.end}`,
        time_zone: form.time_zone,
        split: form.split,
      })) as unknown[];
      setTried(false);
      onPublished(made.length);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="flex flex-col gap-ds-md" onSubmit={submit} aria-label="Publish availability" noValidate>
      <div className="grid gap-ds-sm md:grid-cols-2">
        <Select
          label="Interview stage"
          value={form.stage_id}
          onChange={(e) => set({ stage_id: e.target.value })}
          options={stages.map((s) => ({ value: String(s.id), label: `${s.job_title}: ${s.name} (${s.duration_minutes} min)` }))}
        />
        <Select label="Time zone" value={form.time_zone} onChange={(e) => set({ time_zone: e.target.value })} options={zones.map((z) => ({ value: z, label: z }))} />
      </div>
      <div className="grid gap-ds-sm sm:grid-cols-3">
        <Input label="Date" type="date" value={form.date} onChange={(e) => set({ date: e.target.value })} required />
        <Input label="From" type="time" value={form.start} onChange={(e) => set({ start: e.target.value })} required />
        <Input label="To" type="time" value={form.end} onChange={(e) => set({ end: e.target.value })} required />
      </div>
      <Checkbox
        label="Cut this window into back-to-back slots of the stage's length"
        checked={form.split}
        onChange={(e) => set({ split: e.target.checked })}
      />
      {tried && problem && (
        <Callout tone="danger" title="This time cannot be published" role="alert">
          {problem}
        </Callout>
      )}
      {error && (
        <Callout tone="danger" title="The slots were not published" role="alert">
          {error}
        </Callout>
      )}
      <div>
        <Button type="submit" loading={busy} disabled={!form.stage_id || !form.date}>
          Publish
        </Button>
      </div>
    </form>
  );
}
