import { useDroppable } from "@dnd-kit/core";
import type { ComponentProps } from "react";
import { useDragState } from "./BoardDndContext";
import { Lane, type LaneState } from "./Lane";
import { isDroppable } from "./moves";

type Props = Omit<ComponentProps<typeof Lane>, "state" | "ref">;

/** A lane that takes drops. While a card is dragged, a lane it cannot go to is disabled: it is
 *  dimmed, says so, and is not a drop target for the pointer or the keyboard. The lane the card is
 *  in stays a target, so a card can be put back where it was. Interview and Decision are never
 *  targets. */
export function DroppableLane({ column, ...rest }: Props) {
  const { dragging, targets } = useDragState();
  const home = dragging ? column.stages.includes(dragging.stage) : false;
  const accepts = isDroppable(column) && (targets.includes(column.key) || home);
  const { setNodeRef, isOver } = useDroppable({ id: column.key, disabled: !accepts });
  let state: LaneState = "idle";
  if (dragging) state = !accepts ? (home ? "idle" : "refused") : isOver ? "over" : home ? "idle" : "valid";
  return <Lane ref={setNodeRef} column={column} state={state} {...rest} />;
}
