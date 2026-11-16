import { useState } from "react";
import { Button } from "../../../../../components/ui/Button";
import { Card } from "../../Card";
import { RadioOption } from "../../../interviews/shared/RadioOption";
import { DecisionReasonModal, type DecisionValues } from "./DecisionReasonModal";
import { OUTCOME_ACTIONS, OUTCOME_LABELS } from "./helpers";
import type { Outcome, Packet } from "./types";

type Props = {
  packet: Packet;
  onDecide: (values: DecisionValues) => Promise<unknown>;
};

/** The decision on an interviewed candidate: pick the outcome, then give the reason in the dialog.
 *  Nothing is recorded until a person confirms there. */
export function DecisionForm({ packet, onDecide }: Props) {
  const [outcome, setOutcome] = useState<Outcome | "">("");
  const [asking, setAsking] = useState<Outcome | null>(null);

  return (
    <Card title="Make a decision">
      <form
        aria-label="Decision"
        className="flex flex-col gap-ds-sm"
        onSubmit={(e) => {
          e.preventDefault();
          if (outcome) setAsking(outcome);
        }}
      >
        <fieldset className="m-0 flex min-w-0 flex-col gap-ds-xs border-0 p-0">
          <legend className="mb-1 p-0 text-label-m text-ink">Decision</legend>
          <div className="flex flex-wrap gap-2">
            {(Object.entries(OUTCOME_LABELS) as Array<[Outcome, string]>).map(([value, text]) => (
              <RadioOption key={value} name="outcome" checked={outcome === value} onChange={() => setOutcome(value)}>
                {text}
              </RadioOption>
            ))}
          </div>
        </fieldset>
        <div>
          <Button type="submit" variant={outcome === "reject" ? "danger" : "primary"} disabled={!outcome}>
            {outcome ? OUTCOME_ACTIONS[outcome] : "Record the decision"}
          </Button>
        </div>
      </form>
      <DecisionReasonModal
        outcome={asking}
        majority={packet.panel_majority}
        minReason={packet.min_reason}
        onCancel={() => setAsking(null)}
        onConfirm={async (values) => {
          await onDecide(values);
          setAsking(null);
          setOutcome("");
        }}
      />
    </Card>
  );
}
