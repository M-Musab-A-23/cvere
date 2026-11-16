import { useDraggable } from "@dnd-kit/core";
import { useState, type ComponentProps, type KeyboardEvent } from "react";
import { useDragState } from "./BoardDndContext";
import { BoardCardView } from "./BoardCardView";
import { MoveMenu } from "./MoveMenu";
import type { LaneChoice } from "./moves";

type Props = Omit<ComponentProps<typeof BoardCardView>, "dragging" | "overlay" | "actions"> & {
  /** The lanes the card could go to and whether the server allows each. */
  choices: readonly LaneChoice[];
  /** A lane was chosen from the "Move to..." menu. */
  onMove: (laneKey: string) => void;
};

/** A board card that can be picked up with the mouse, a long press or the keyboard (Space, then
 *  the arrow keys, then Space again), or moved with the "Move to..." menu (the more button, or the
 *  M key while the card has focus). The card stays a group with its own link; it is focusable so the
 *  keyboard can pick it up. */
export function DraggableCard({ card, choices, onMove, ...rest }: Props) {
  const { attributes, listeners, setNodeRef, isDragging } = useDraggable({ id: card.application_id });
  const { sourceLabel } = useDragState();
  const [menuOpen, setMenuOpen] = useState(false);
  // The library describes the card as a button. It holds a link, so it stays a group: a button
  // inside a button is not valid, and aria-pressed is not allowed on a group. Only the attributes
  // that fit a group are passed on.
  const { tabIndex, "aria-roledescription": roleDescription, "aria-describedby": describedBy } = attributes;

  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    const onCard = event.target === event.currentTarget;
    if (onCard && event.key.toLowerCase() === "m" && !event.ctrlKey && !event.metaKey && !event.altKey) {
      event.preventDefault();
      setMenuOpen(true);
      return;
    }
    (listeners?.onKeyDown as ((e: KeyboardEvent<HTMLDivElement>) => void) | undefined)?.(event);
  };

  return (
    <BoardCardView
      ref={setNodeRef}
      card={card}
      dragging={isDragging}
      sourceLabel={sourceLabel ?? undefined}
      tabIndex={tabIndex}
      aria-roledescription={roleDescription}
      aria-describedby={describedBy}
      {...listeners}
      onKeyDown={onKeyDown}
      actions={
        <MoveMenu
          label={card.label}
          choices={choices}
          open={menuOpen}
          onOpenChange={setMenuOpen}
          onChoose={(laneKey) => {
            setMenuOpen(false);
            onMove(laneKey);
          }}
        />
      }
      {...rest}
    />
  );
}
