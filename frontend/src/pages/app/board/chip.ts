// What the chip on the dragged card says about the lane under it.
import { laneStateFor } from "./laneState";
import type { Card, Column, Move } from "./types";

export type MoveChipState =
  | { kind: "none" }
  | { kind: "allowed"; from: string; to: string }
  | { kind: "blocked"; to: string };

/** The chip for the card over a lane (or over none). Over the lane it came from, the chip is the
 *  same as over no lane: there is nowhere new to go. */
export function chipFor(
  card: Pick<Card, "stage">,
  overKey: string | null,
  columns: readonly Column[],
  moves: readonly Move[]
): MoveChipState {
  const target = overKey ? columns.find((c) => c.key === overKey) : undefined;
  if (!target) return { kind: "none" };
  const state = laneStateFor(card, target, moves, true);
  if (state === "blocked") return { kind: "blocked", to: target.label };
  if (state === "active") {
    const source = columns.find((c) => c.stages.includes(card.stage));
    return { kind: "allowed", from: source?.label ?? "", to: target.label };
  }
  return { kind: "none" };
}
