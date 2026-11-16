import { useRef, useState, type FormEvent } from "react";
import { Badge } from "../../../../components/ui/Badge";
import { Button } from "../../../../components/ui/Button";
import { Callout } from "../../../../components/ui/Callout";
import { Checkbox } from "../../../../components/ui/Checkbox";
import { Input } from "../../../../components/ui/Input";
import { emptyStage, stageProblem, toggleItem } from "./stage";
import type { Person, PlanDimension, StageDraft } from "./types";

export { emptyStage };

type Props = {
  initial: StageDraft;
  dimensions: readonly PlanDimension[];
  interviewers: readonly Person[];
  durationRange: readonly [number, number];
  onSave: (stage: StageDraft) => Promise<unknown>;
  onCancel: () => void;
};

/** The form for one interview stage: name, length, the rubric dimensions it covers and who
 *  interviews. It explains what is missing before it saves; the server checks the same rules. */
export function StageEditor({ initial, dimensions, interviewers, durationRange, onSave, onCancel }: Props) {
  const [stage, setStage] = useState<StageDraft>(initial);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [tried, setTried] = useState(false);
  const nameRef = useRef<HTMLInputElement>(null);
  const problem = stageProblem(stage, durationRange);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setTried(true);
    if (problem) {
      if (!stage.name.trim()) nameRef.current?.focus();
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await onSave({ ...stage, name: stage.name.trim(), duration_minutes: Number(stage.duration_minutes) });
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="glass-card flex min-w-0 flex-col gap-ds-md p-ds-lg" onSubmit={submit} aria-label="Interview stage" noValidate>
      <div className="grid gap-ds-sm md:grid-cols-2">
        <Input
          ref={nameRef}
          label="Stage name"
          value={stage.name}
          onChange={(e) => setStage({ ...stage, name: e.target.value })}
          placeholder="Technical"
          maxLength={100}
          required
        />
        <Input
          label="Duration (minutes)"
          type="number"
          min={durationRange[0]}
          max={durationRange[1]}
          step={5}
          value={stage.duration_minutes}
          onChange={(e) => setStage({ ...stage, duration_minutes: e.target.value })}
          required
        />
      </div>
      <fieldset className="m-0 flex min-w-0 flex-col gap-ds-xs border-0 p-0">
        <legend className="mb-1 p-0 text-label-m text-ink">Rubric dimensions this stage covers</legend>
        <p className="m-0 text-label-s text-ink-muted">Dimensions marked &quot;interview evidence&quot; are chosen to start with.</p>
        {dimensions.map((d) => (
          <Checkbox
            key={d.key}
            checked={stage.dimension_keys.includes(d.key)}
            onChange={() => setStage({ ...stage, dimension_keys: toggleItem(stage.dimension_keys, d.key) })}
            label={
              <span className="flex flex-wrap items-center gap-2">
                {d.name}
                {d.interview && <Badge tone="info" noDot>interview evidence</Badge>}
                {d.must_have && <Badge noDot>must-have</Badge>}
              </span>
            }
          />
        ))}
      </fieldset>
      <fieldset className="m-0 flex min-w-0 flex-col gap-ds-xs border-0 p-0">
        <legend className="mb-1 p-0 text-label-m text-ink">Interviewers on this stage</legend>
        {interviewers.length === 0 ? (
          <p className="m-0 text-body-s text-ink-muted">Assign interviewers to the job first.</p>
        ) : (
          interviewers.map((u) => (
            <Checkbox
              key={u.id}
              checked={stage.interviewer_ids.includes(u.id)}
              onChange={() => setStage({ ...stage, interviewer_ids: toggleItem(stage.interviewer_ids, u.id) })}
              label={u.full_name}
            />
          ))
        )}
      </fieldset>
      {tried && problem && (
        <Callout tone="danger" title="This stage cannot be saved yet" role="alert">
          {problem}
        </Callout>
      )}
      {error && (
        <Callout tone="danger" title="The stage was not saved" role="alert">
          {error}
        </Callout>
      )}
      <div className="flex flex-wrap gap-ds-xs">
        <Button type="submit" loading={busy}>
          Save stage
        </Button>
        <Button variant="ghost" onClick={onCancel} disabled={busy}>
          Cancel
        </Button>
      </div>
    </form>
  );
}
