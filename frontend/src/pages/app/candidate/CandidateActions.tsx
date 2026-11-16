import { Button } from "../../../components/ui/Button";
import type { Decision, Move } from "../board/types";
import { ACTION_LABELS } from "./constants";

type Props = {
  /** The moves the server allows from the candidate's stage. */
  available: readonly Move[];
  onDecision: (decision: Decision) => void;
  /** Staff may start an assessment again once the CV is read and none is running. */
  canAssess: boolean;
  assessLabel: string;
  assessBusy: boolean;
  onAssess: () => void;
};

/** The stage actions and Re-assess. Each is a button for a person to press; shortlist is the
 *  primary action. The set is whatever the server lists for the stage, so nothing is offered that
 *  the API would refuse. */
export function CandidateActions({ available, onDecision, canAssess, assessLabel, assessBusy, onAssess }: Props) {
  return (
    <div className="flex flex-wrap items-center gap-ds-xs" role="group" aria-label="Candidate actions">
      <Button variant="secondary" icon="refresh" disabled={!canAssess} loading={assessBusy} onClick={onAssess}>
        {assessLabel}
      </Button>
      {available.map((move) => (
        <Button
          key={move.decision}
          variant={move.decision === "shortlist" ? "primary" : "secondary"}
          onClick={() => onDecision(move.decision)}
        >
          {ACTION_LABELS[move.decision]}
        </Button>
      ))}
    </div>
  );
}
