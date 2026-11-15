// What a person may do with a card, worked out from the server's table of moves. Nothing here
// invents a rule: a lane is allowed only when the response lists a move from the card's stage to
// that lane, and a lane the server marks as not droppable (Interview, Decision) never is.
import { moveFor, needsReason } from "./helpers";
import type { Card, Column, Decision, Move } from "./types";

/** True for a lane a card can be dropped in at all. Interview and Decision are filled by a booking
 *  and by the decision flow, so they are never drop targets. */
export function isDroppable(column: Column): boolean {
  return !column.disabled && column.droppable !== false;
}

export type LaneChoice = {
  key: string;
  label: string;
  /** The card is in this lane already. */
  current: boolean;
  /** The server has a move from the card's stage to this lane. */
  allowed: boolean;
  move?: Move;
};

/** Every lane a card could go to, with whether the server allows it from where the card is. The
 *  drag targets and the "Move to..." menu both read this, so they always agree. */
export function laneChoices(card: Pick<Card, "stage">, columns: readonly Column[], moves: readonly Move[]): LaneChoice[] {
  return columns.filter(isDroppable).map((column) => {
    const move = moveFor(moves, card, column.key);
    return { key: column.key, label: column.label, current: column.stages.includes(card.stage), allowed: Boolean(move), move };
  });
}

/** The keys of the lanes the card may be dropped in, not counting the one it is in. */
export function allowedLanes(card: Pick<Card, "stage">, columns: readonly Column[], moves: readonly Move[]): string[] {
  return laneChoices(card, columns, moves)
    .filter((c) => c.allowed)
    .map((c) => c.key);
}

/** Whether a move needs a written reason before it is sent. Rejecting always asks for one. The
 *  server only insists when the move goes against the suggestion (or reopens a rejection), but a
 *  rejection is the decision a person should explain. */
export function askForReason(move: Move, card: Pick<Card, "suggested">): boolean {
  return move.decision === "reject" || needsReason(move, card);
}

const UNDOES: Partial<Record<Decision, Decision>> = { shortlist: "undo", reject: "undo_reject" };

/** The move that takes a decision back, or undefined for a decision with no undo (the undos
 *  themselves). Shortlist is undone by undo, reject by undo_reject. */
export function undoFor(moves: readonly Move[], move: Move): Move | undefined {
  const undo = UNDOES[move.decision];
  return undo ? moves.find((m) => m.decision === undo && m.from === move.to) : undefined;
}

export type ReasonPrompt = {
  title: string;
  confirmLabel: string;
  warning?: { title: string; body: string };
};

/** The words of the reason dialog for a move. */
export function reasonPrompt(move: Move, card: Pick<Card, "label" | "suggested">): ReasonPrompt {
  if (move.decision === "reject") {
    return {
      title: `Reject ${card.label}`,
      confirmLabel: "Reject",
      warning: card.suggested
        ? { title: "This goes against the suggestion", body: `The system suggested shortlisting ${card.label}. Rejecting needs a reason.` }
        : undefined,
    };
  }
  if (move.decision === "undo_reject") {
    return {
      title: `Reopen ${card.label}`,
      confirmLabel: "Reopen",
      warning: {
        title: "Reopening needs a reason",
        body: "The candidate will be shown as under review again.",
      },
    };
  }
  return {
    title: `Shortlist ${card.label}`,
    confirmLabel: "Shortlist",
    warning: {
      title: "This goes against the suggestion",
      body: `The system did not suggest ${card.label}. Shortlisting needs a reason.`,
    },
  };
}
