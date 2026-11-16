import { useState } from "react";
import { api } from "../../../../api.js";
import { PageError } from "../../../../components/app/PageError";
import { Button } from "../../../../components/ui/Button";
import { Callout } from "../../../../components/ui/Callout";
import { EmptyState } from "../../../../components/ui/EmptyState";
import { Modal } from "../../../../components/ui/Modal";
import { Skeleton } from "../../../../components/ui/Skeleton";
import { useToast } from "../../../../components/ui/Toast";
import useLoad from "../../../../utils/useLoad.js";
import { Card } from "../../candidate/Card";
import { StageEditor, emptyStage } from "../shared/StageEditor";
import type { Person, PlanDimension, StageDraft, StageInfo } from "../shared/types";

type Plan = { dimensions: PlanDimension[]; stages: StageInfo[]; duration_range: [number, number] };
type People = { assigned: Person[] };

/** The job's interview plan: stages in order, each with its dimensions and interviewers. Staff add,
 *  edit, move and remove stages; removing one asks first. */
export function StagePlan({ jobId, version }: { jobId: number; version: number }) {
  const { data, error, loading, reload, retry } = useLoad<[Plan, People]>(
    () => Promise.all([api.interviewPlan(jobId) as Promise<Plan>, api.jobInterviewers(jobId) as Promise<People>]),
    [jobId, version]
  );
  const [editing, setEditing] = useState<"new" | number | null>(null);
  const [removing, setRemoving] = useState<StageInfo | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const toast = useToast();

  if (loading && !data) return <Skeleton className="h-40 w-full" />;
  if (!data) return <PageError title="The interview plan could not be loaded" message={error?.message} onRetry={retry} />;
  const [plan, people] = data;
  const names = Object.fromEntries(plan.dimensions.map((d) => [d.key, d.name]));
  const stages = [...plan.stages].sort((a, b) => a.position - b.position);

  async function save(stage: StageDraft, id?: number) {
    if (id) await api.updateStage(id, stage);
    else await api.createStage(jobId, stage);
    toast.show({ message: id ? "Stage saved" : "Stage added" });
    setEditing(null);
    reload();
  }

  async function run(name: string, fn: () => Promise<unknown>, done: string) {
    setActionError(null);
    setBusy(name);
    try {
      await fn();
      toast.show({ message: done });
      reload();
    } catch (err) {
      setActionError((err as Error).message);
    } finally {
      setBusy(null);
    }
  }

  // The server stores each stage's position as given, so a move swaps the positions of the stage
  // and its neighbour.
  const withPosition = (stage: StageInfo, position: number) => ({
    name: stage.name,
    position,
    duration_minutes: stage.duration_minutes,
    dimension_keys: stage.dimension_keys,
    interviewer_ids: stage.interviewers.map((u) => u.id),
  });
  const move = (stage: StageInfo, by: -1 | 1) => {
    const target = stages[stages.indexOf(stage) + by];
    if (!target) return;
    run(
      `move-${stage.id}`,
      async () => {
        await api.updateStage(stage.id, withPosition(stage, target.position));
        await api.updateStage(target.id, withPosition(target, stage.position));
      },
      `${stage.name} moved ${by < 0 ? "up" : "down"}`
    );
  };

  const editorProps = {
    dimensions: plan.dimensions,
    interviewers: people.assigned,
    durationRange: plan.duration_range,
    onCancel: () => setEditing(null),
  };

  return (
    <Card
      title="Interview plan"
      aside={
        editing === null && plan.dimensions.length > 0 ? (
          <Button variant="secondary" icon="plus" onClick={() => setEditing("new")}>
            Add stage
          </Button>
        ) : undefined
      }
    >
      {plan.dimensions.length === 0 && (
        <Callout tone="info" title="Approve a rubric first">
          Approve a rubric before planning interviews; each stage covers some of its dimensions.
        </Callout>
      )}
      {actionError && (
        <Callout tone="danger" title="That did not work" role="alert">
          {actionError}
        </Callout>
      )}
      {stages.length === 0 && editing === null && plan.dimensions.length > 0 && (
        <EmptyState title="No stages yet" icon="calendar">
          Add one for each interview a candidate goes through.
        </EmptyState>
      )}
      <ol className="m-0 flex list-none flex-col gap-ds-sm p-0" aria-label="Stages">
        {stages.map((stage, i) =>
          editing === stage.id ? (
            <li key={stage.id}>
              <StageEditor
                {...editorProps}
                initial={{
                  name: stage.name,
                  position: stage.position,
                  duration_minutes: stage.duration_minutes,
                  dimension_keys: stage.dimension_keys,
                  interviewer_ids: stage.interviewers.map((u) => u.id),
                }}
                onSave={(s) => save(s, stage.id)}
              />
            </li>
          ) : (
            <li key={stage.id} className="flex flex-col gap-1 rounded-lg border border-line-subtle p-ds-md">
              <div className="flex flex-wrap items-start justify-between gap-ds-sm">
                <h3 className="text-label-m text-ink">
                  {stage.position}. {stage.name} <span className="text-ink-muted">· {stage.duration_minutes} min</span>
                </h3>
                {editing === null && (
                  <div className="flex flex-wrap gap-1">
                    <Button variant="ghost" onClick={() => move(stage, -1)} disabled={i === 0} loading={busy === `move-${stage.id}`} aria-label={`Move ${stage.name} up`}>
                      Up
                    </Button>
                    <Button variant="ghost" onClick={() => move(stage, 1)} disabled={i === stages.length - 1} aria-label={`Move ${stage.name} down`}>
                      Down
                    </Button>
                    <Button variant="ghost" onClick={() => setEditing(stage.id)} aria-label={`Edit ${stage.name}`}>
                      Edit
                    </Button>
                    <Button variant="ghost" onClick={() => setRemoving(stage)} aria-label={`Delete ${stage.name}`}>
                      Delete
                    </Button>
                  </div>
                )}
              </div>
              <p className="m-0 text-body-s text-ink-secondary">
                <span className="text-ink-muted">Covers:</span> {stage.dimension_keys.map((k) => names[k] ?? k).join(", ")}
              </p>
              <p className="m-0 text-body-s text-ink-secondary">
                <span className="text-ink-muted">Interviewers:</span> {stage.interviewers.map((u) => u.full_name).join(", ")}
              </p>
            </li>
          )
        )}
      </ol>
      {editing === "new" && <StageEditor {...editorProps} initial={emptyStage(plan.dimensions)} onSave={(s) => save(s)} />}
      <Modal open={removing !== null} title="Delete this stage" onClose={() => busy !== "delete" && setRemoving(null)}>
        <p className="m-0 text-body-s text-ink-secondary">
          Delete <strong className="text-ink">{removing?.name}</strong> from the interview plan? Candidates already invited to it keep their
          invitation.
        </p>
        <div className="flex flex-wrap justify-end gap-ds-xs">
          <Button variant="ghost" onClick={() => setRemoving(null)} disabled={busy === "delete"}>
            Cancel
          </Button>
          <Button
            variant="danger"
            loading={busy === "delete"}
            onClick={() => {
              const stage = removing;
              if (!stage) return;
              run("delete", () => api.deleteStage(stage.id), `${stage.name} was deleted`).then(() => setRemoving(null));
            }}
          >
            Delete stage
          </Button>
        </div>
      </Modal>
    </Card>
  );
}
