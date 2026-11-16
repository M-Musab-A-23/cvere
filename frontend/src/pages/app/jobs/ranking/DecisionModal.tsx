import { useEffect, useState, type FormEvent } from "react";
import { Button } from "../../../../components/ui/Button";
import { Callout } from "../../../../components/ui/Callout";
import { Modal } from "../../../../components/ui/Modal";
import { Textarea } from "../../../../components/ui/Textarea";
import type { Decision } from "../../board/types";
import type { RankItem } from "../../candidate/types";
import { MIN_REASON, disagreeingItems, reasonProblem } from "./rankingHelpers";

const VERBS: Record<Decision, string> = {
  shortlist: "Shortlist",
  reject: "Reject",
  undo: "Undo shortlist for",
  undo_reject: "Undo rejection for",
};

type Props = {
  decision: Decision | null;
  items: readonly RankItem[];
  busy: boolean;
  error: string | null;
  onCancel: () => void;
  onConfirm: (reason: string | undefined) => void;
};

/** Confirms a decision on the selected candidates, in the reason dialog. The server records who
 *  decided. A written reason is needed when the decision goes against the system's suggestion, and
 *  always when a rejection is undone. */
export function DecisionModal({ decision, items, busy, error, onCancel, onConfirm }: Props) {
  const [reason, setReason] = useState("");
  const [touched, setTouched] = useState(false);

  useEffect(() => {
    setReason("");
    setTouched(false);
  }, [decision]);

  if (!decision) return null;
  const disagreeing = disagreeingItems(items, decision);
  const needsReason = disagreeing.length > 0;
  const problem = needsReason ? reasonProblem(reason) : null;

  function submit(event: FormEvent) {
    event.preventDefault();
    setTouched(true);
    if (!problem) onConfirm(needsReason ? reason.trim() : undefined);
  }

  const title = `${VERBS[decision]} ${items.length} ${items.length === 1 ? "candidate" : "candidates"}`;
  return (
    <Modal open title={title} onClose={busy ? () => undefined : onCancel}>
      <form className="flex flex-col gap-ds-md" onSubmit={submit} noValidate aria-label={title}>
        <p className="m-0 font-mono text-mono-s text-ink-muted">{items.map((i) => i.label).join(", ")}</p>
        {error && (
          <Callout tone="danger" title="The decision was not recorded" role="alert">
            {error}
          </Callout>
        )}
        {needsReason && (
          <>
            <Callout tone="warning" title="This needs a reason">
              {decision === "undo_reject"
                ? "Reopening a rejected candidate needs a reason. The candidate will be shown as under review again."
                : `${decision === "shortlist" ? "The system did not suggest " : "The system suggested shortlisting "}${disagreeing
                    .map((i) => i.label)
                    .join(", ")}. This decision goes against that, so it needs a reason.`}
            </Callout>
            <Textarea
              data-autofocus
              label="Reason"
              required
              rows={3}
              maxLength={2000}
              helper={`Recorded with the decision. At least ${MIN_REASON} characters.`}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              error={touched && problem ? problem : undefined}
            />
          </>
        )}
        <div className="flex flex-wrap justify-end gap-ds-xs">
          <Button variant="ghost" onClick={onCancel} disabled={busy}>
            Cancel
          </Button>
          <Button type="submit" variant={decision === "reject" ? "danger" : "primary"} loading={busy} disabled={touched && Boolean(problem)}>
            Confirm
          </Button>
        </div>
      </form>
    </Modal>
  );
}
