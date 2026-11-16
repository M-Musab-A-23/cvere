import { useEffect, useState, type FormEvent } from "react";
import { Button } from "../../../components/ui/Button";
import { Callout } from "../../../components/ui/Callout";
import { Modal } from "../../../components/ui/Modal";
import { Textarea } from "../../../components/ui/Textarea";
import { MIN_NOTE } from "../candidate/tabs/decision/helpers";

export type ApprovalAction = "approve" | "return";

type Props = {
  action: ApprovalAction | null;
  label: string;
  busy: boolean;
  error: string | null;
  onCancel: () => void;
  onConfirm: (note: string) => void;
};

const TITLES: Record<ApprovalAction, string> = { approve: "Approve the offer", return: "Return the offer" };

/** The approver's dialog. A note is optional to approve and required to return the offer, as the
 *  server requires. */
export function ApprovalDialog({ action, label, busy, error, onCancel, onConfirm }: Props) {
  const [note, setNote] = useState("");
  const [touched, setTouched] = useState(false);
  useEffect(() => {
    setNote("");
    setTouched(false);
  }, [action]);
  if (!action) return null;
  const required = action === "return";
  const short = note.trim().length < MIN_NOTE;
  const problem = required && short ? `Write a note of at least ${MIN_NOTE} characters to say why.` : null;

  function submit(event: FormEvent) {
    event.preventDefault();
    setTouched(true);
    if (!problem) onConfirm(note.trim());
  }

  return (
    <Modal open title={`${TITLES[action]} for ${label}`} onClose={busy ? () => undefined : onCancel}>
      <form className="flex flex-col gap-ds-md" onSubmit={submit} noValidate aria-label={TITLES[action]}>
        <Textarea
          data-autofocus
          label="Note"
          rows={3}
          required={required}
          value={note}
          onChange={(e) => setNote(e.target.value)}
          helper={required ? `Required. At least ${MIN_NOTE} characters; the proposer reads it.` : "Optional. Kept with the approval."}
          error={touched && problem ? problem : undefined}
        />
        {error && (
          <Callout tone="danger" title="Nothing was recorded" role="alert">
            {error}
          </Callout>
        )}
        <div className="flex flex-wrap justify-end gap-ds-xs">
          <Button variant="ghost" onClick={onCancel} disabled={busy}>
            Cancel
          </Button>
          <Button type="submit" variant={required ? "secondary" : "primary"} loading={busy}>
            {action === "approve" ? "Approve the offer" : "Return with a note"}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
