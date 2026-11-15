import { useDraggable } from "@dnd-kit/core";
import type { ComponentProps } from "react";
import { BoardCardView } from "./BoardCardView";

type Props = Omit<ComponentProps<typeof BoardCardView>, "dragging" | "overlay">;

/** A board card that can be picked up with the mouse, a long press or the keyboard (Space, then
 *  the arrow keys, then Space again). The card stays a group with its own link; it is focusable so
 *  the keyboard can pick it up. */
export function DraggableCard({ card, ...rest }: Props) {
  const { attributes, listeners, setNodeRef, isDragging } = useDraggable({ id: card.application_id });
  // The library describes the card as a button. It holds a link, so it stays a group: a button
  // inside a button is not valid, and aria-pressed is not allowed on a group. Only the attributes
  // that fit a group are passed on.
  const { tabIndex, "aria-roledescription": roleDescription, "aria-describedby": describedBy } = attributes;
  return (
    <BoardCardView
      ref={setNodeRef}
      card={card}
      dragging={isDragging}
      tabIndex={tabIndex}
      aria-roledescription={roleDescription}
      aria-describedby={describedBy}
      {...listeners}
      {...rest}
    />
  );
}
