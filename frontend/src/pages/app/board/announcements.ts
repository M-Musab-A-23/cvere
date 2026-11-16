// What a screen reader hears while a card is picked up, moved, dropped or put back. The drag library
// speaks these through its own live region.
import type { Announcements, ScreenReaderInstructions } from "@dnd-kit/core";
import { laneStateFor } from "./laneState";
import { columnOf } from "./helpers";
import type { Card, Column, Move } from "./types";

export const instructions: ScreenReaderInstructions = {
  draggable:
    "To pick up a candidate card, press Space or Enter. Use the left and right arrow keys to choose a lane, " +
    "then press Space or Enter to drop it, or Escape to cancel. You can also press M to open the Move to menu.",
};

/** Builds the announcements for the cards and lanes on screen now. Every one names the lanes, so a
 *  person who cannot see the board knows where the card is, where it is and where it would go. */
export function makeAnnouncements(cards: readonly Card[], columns: readonly Column[], moves: readonly Move[]): Announcements {
  const cardOf = (id: unknown) => cards.find((c) => c.application_id === Number(id));
  const laneName = (key: unknown) => columns.find((c) => c.key === String(key))?.label ?? String(key);
  const homeName = (card: Card) => laneName(columnOf(columns, card));
  const stateOver = (card: Card, key: unknown) => {
    const column = columns.find((c) => c.key === String(key));
    return column ? laneStateFor(card, column, moves, true) : "blocked";
  };

  // The library may report an over target in the same tick as the pickup (the first collision). That
  // is not a move, and it must not replace "Picked up ..." before the person has pressed a key.
  // Coming back to the lane the card started in later is announced as usual.
  let justPicked = false;
  let moved = false;

  return {
    onDragStart({ active }) {
      justPicked = true;
      moved = false;
      setTimeout(() => (justPicked = false), 0);
      const card = cardOf(active.id);
      return card ? `Picked up ${card.label} from ${homeName(card)}` : undefined;
    },
    onDragOver({ active, over }) {
      const card = cardOf(active.id);
      if (!card || justPicked) return undefined;
      if (!over) return moved ? `${card.label} is not over a lane` : undefined;
      const state = stateOver(card, over.id);
      if (state === "source" && !moved) return undefined;
      moved = true;
      if (state === "source") return `Over ${laneName(over.id)}, where ${card.label} started`;
      if (state === "blocked") return `Over ${laneName(over.id)}, not allowed from ${homeName(card)}`;
      return `Over ${laneName(over.id)}, allowed`;
    },
    onDragEnd({ active, over }) {
      const card = cardOf(active.id);
      if (!card) return undefined;
      if (!over) return `${card.label} was dropped outside the lanes, it stays in ${homeName(card)}`;
      const state = stateOver(card, over.id);
      if (state === "allowed" || state === "active") return `Moved ${card.label} from ${homeName(card)} to ${laneName(over.id)}`;
      if (state === "blocked") return `${card.label} cannot move to ${laneName(over.id)} from ${homeName(card)}, it stays in ${homeName(card)}`;
      return `${card.label} stays in ${homeName(card)}`;
    },
    onDragCancel({ active }) {
      const card = cardOf(active.id);
      return card ? `Move cancelled, ${card.label} stays in ${homeName(card)}` : undefined;
    },
  };
}
