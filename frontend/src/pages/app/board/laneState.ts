// How a lane looks while a card is dragged, worked out from the server's table of moves.
import { moveFor } from "./helpers";
import { isDroppable } from "./moves";
import type { Card, Column, Move } from "./types";

/** idle: nothing is dragged. source: the lane the card came from. allowed: the card may be dropped
 *  here. active: allowed, and the pointer (or the keyboard) is over it. blocked: the server has no
 *  such move, so a drop does nothing. */
export type LaneState = "idle" | "source" | "allowed" | "active" | "blocked";

/** The state of one lane for the card being dragged. A lane nothing is dropped into (Interview,
 *  Decision) is always blocked. */
export function laneStateFor(
  card: Pick<Card, "stage"> | null,
  column: Column,
  moves: readonly Move[],
  over: boolean
): LaneState {
  if (!card) return "idle";
  if (column.stages.includes(card.stage)) return "source";
  if (!isDroppable(column) || !moveFor(moves, card, column.key)) return "blocked";
  return over ? "active" : "allowed";
}
