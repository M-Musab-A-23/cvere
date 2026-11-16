import { useDroppable } from "@dnd-kit/core";
import type { ComponentProps } from "react";
import { useDragState } from "./BoardDndContext";
import { Lane } from "./Lane";
import { laneStateFor } from "./laneState";

type Props = Omit<ComponentProps<typeof Lane>, "state" | "ref">;

/** A lane that takes drops. Every lane is a drop target while a card is dragged, so the pointer and
 *  the keyboard can reach a lane the card cannot go to and say why; dropping there does nothing.
 *  The lane the card is in stays a target, so a card can be put back where it was. */
export function DroppableLane({ column, ...rest }: Props) {
  const { dragging, moves, sourceLabel } = useDragState();
  const { setNodeRef, isOver } = useDroppable({ id: column.key });
  const state = laneStateFor(dragging, column, moves, isOver);
  return <Lane ref={setNodeRef} column={column} state={state} sourceLabel={sourceLabel ?? undefined} {...rest} />;
}
