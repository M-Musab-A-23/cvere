import { useEffect, useState, type FormEvent } from "react";
import { Button } from "../../../../../components/ui/Button";
import { Callout } from "../../../../../components/ui/Callout";
import { Checkbox } from "../../../../../components/ui/Checkbox";
import { Modal } from "../../../../../components/ui/Modal";
import { Textarea } from "../../../../../components/ui/Textarea";
import { MIN_REASON, OUTCOME_ACTIONS, OUTCOME_LABELS, againstPanel, reasonProblem } from "./helpers";
import type { Outcome } from "./types";

export type DecisionValues = { outcome: Outcome; reason: string; confirmAgainstPanel: boolean };

type Props = {
  outcome: Outcome | null;
  majority: string | null;
  minReason?: number;
  onConfirm: (values: DecisionValues) => Promise<unknown>;
  onCancel: () => void;
};

/** The reason dialog for a decision (Figma "Modal/Reason"). A decision against what most
 *  interviewers recommended shows a warning and needs a confirmation and a reason that says so. */
export function DecisionReasonModal({ outcome, majority, minReason = MIN_REASON, onConfirm, onCancel }: Props) {
  const [reason, setReason] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const [touched, setTouched] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setReason("");
    setConfirmed(false);
    setTouched(false);
    setError(null);
  }, [outcome]);

  if (!outcome) return null;
  const against = againstPanel(outcome, majority);
  const problem = reasonProblem(outcome, reason, majority, minReason);
  const remaining = Math.max(0, minReason - reason.trim().length);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setTouched(true);
    if (!outcome || problem || (against && !confirmed)) return;
    setBusy(true);
    setError(null);
    try {
      await onConfirm({ outcome, reason: reason.trim(), confirmAgainstPanel: against && confirmed });
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal open title={OUTCOME_LABELS[outcome]} onClose={busy ? () => undefined : onCancel}>
      <form className="flex flex-col gap-ds-md" onSubmit={submit} aria-label="Decision reason" noValidate>
        {outcome === "offer" && (
          <p className="m-0 text-body-s text-ink-secondary">An offer needs the approval of an admin other than you before it is made.</p>
        )}
        {against && (
          <Callout tone="warning" title="This goes against the panel">
            <p className="m-0">
              Most interviewers recommended <strong>{majority}</strong>, and this decision is the opposite. Say so in your reason
              (for example, &ldquo;Against the panel: &hellip;&rdquo;). It will be flagged in the audit log and on the dashboard.
            </p>
            <Checkbox
              className="mt-ds-xs"
              checked={confirmed}
              onChange={(e) => setConfirmed(e.target.checked)}
              label="I understand and confirm this decision."
              error={touched && !confirmed ? "Confirm that you are going against the panel." : undefined}
            />
          </Callout>
        )}
        <Textarea
          data-autofocus
          label="Reason"
          rows={4}
          required
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          helper={remaining > 0 ? `At least ${minReason} characters. ${remaining} to go.` : "Kept with the decision and shown to the approver."}
          error={touched && problem ? problem : undefined}
        />
        {error && (
          <Callout tone="danger" title="The decision was not recorded" role="alert">
            {error}
          </Callout>
        )}
        <div className="flex flex-wrap justify-end gap-ds-xs">
          <Button variant="ghost" onClick={onCancel} disabled={busy}>
            Cancel
          </Button>
          <Button type="submit" variant={outcome === "reject" ? "danger" : "primary"} loading={busy}>
            {OUTCOME_ACTIONS[outcome]}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
