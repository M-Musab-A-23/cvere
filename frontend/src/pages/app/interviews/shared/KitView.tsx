import { useState } from "react";
import { Button } from "../../../../components/ui/Button";
import { Callout } from "../../../../components/ui/Callout";
import { KitEditor } from "./KitEditor";
import { KitQuestionItem } from "./KitQuestionItem";
import type { Kit, KitDimension } from "./types";

const SOURCE_LABELS: Record<string, string> = {
  llm: "written by the local model",
  fallback: "template questions",
  edited: "edited",
};

type Props = {
  kit: Kit | null | undefined;
  /** Given only to those who may edit; turns on the editor. Saving makes a new version. */
  onSave?: (dimensions: KitDimension[]) => Promise<unknown>;
  /** Show the level anchors of each dimension, for the interviewer. */
  showAnchors?: boolean;
};

/** The questions of one interview kit, by dimension. */
export function KitView({ kit, onSave, showAnchors = false }: Props) {
  const [editing, setEditing] = useState(false);
  if (!kit) return null;
  if (kit.status === "generating") {
    const queued = kit.job_status === "queued" && kit.queue_position ? ` (queued, position ${kit.queue_position})` : "…";
    return (
      <p className="m-0 text-body-s text-ink-muted" role="status">
        Preparing the interview kit{queued}
      </p>
    );
  }
  if (kit.status === "failed") {
    return (
      <Callout tone="danger" title="The kit could not be made" role="alert">
        {kit.error}
      </Callout>
    );
  }
  if (editing && onSave) {
    return (
      <KitEditor
        kit={kit}
        onCancel={() => setEditing(false)}
        onSave={async (dims) => {
          await onSave(dims);
          setEditing(false);
        }}
      />
    );
  }
  const sourceLabel = SOURCE_LABELS[kit.source] ?? kit.source;
  return (
    <div className="flex flex-col gap-ds-md">
      {kit.stale && (
        <Callout tone="warning" title="Kit may be out of date, regenerate">
          The candidate was assessed or verified again after these questions were written.
        </Callout>
      )}
      <p className="m-0 text-label-s text-ink-muted">
        Version {kit.version} · {sourceLabel}
        {kit.seconds != null && kit.source !== "edited" ? ` · ${kit.seconds} s` : ""}
      </p>
      {kit.dimensions.map((d) => (
        <section key={d.key} aria-label={`Questions on ${d.name}`} className="flex flex-col gap-ds-xs">
          <h4 className="text-label-m text-ink">{d.name}</h4>
          {showAnchors && d.anchors && (
            <ol aria-label={`${d.name} anchors`} className="m-0 flex list-none flex-col gap-1 p-0 text-body-s text-ink-secondary">
              {Object.entries(d.anchors).map(([level, text]) => (
                <li key={level}>
                  <strong className="text-ink">{level}</strong> {text}
                </li>
              ))}
            </ol>
          )}
          <ul className="m-0 flex list-none flex-col gap-ds-sm p-0">
            {d.questions.map((q) => (
              <KitQuestionItem key={q.id} question={q} />
            ))}
          </ul>
        </section>
      ))}
      {kit.notes && kit.notes.length > 0 && (
        <details className="text-body-s text-ink-secondary">
          <summary className="focus-ring cursor-pointer rounded-sm text-label-m text-ink">Notes on this kit ({kit.notes.length})</summary>
          <ul className="mt-2 list-disc pl-5">
            {kit.notes.map((n) => (
              <li key={n}>{n}</li>
            ))}
          </ul>
        </details>
      )}
      {onSave && (
        <div>
          <Button variant="secondary" onClick={() => setEditing(true)}>
            Edit questions
          </Button>
        </div>
      )}
    </div>
  );
}
