// What a screen reader hears while a card is picked up, moved, dropped or put back. The drag library
// speaks these through its own live region.
import type { Announcements, ScreenReaderInstructions } from "@dnd-kit/core";
import { allowedLanes } from "./moves";
import { columnOf } from "./helpers";
import type { Card, Column, Move } from "./types";

export const instructions: ScreenReaderInstructions = {
  draggable:
    "To pick up a candidate card, press Space or Enter. Use the left and right arrow keys to choose a lane, " +
    "then press Space or Enter to drop it, or Escape to cancel. You can also press M to open the Move to menu.",
};

function list(names: string[]): string {
  if (names.length <= 1) return names.join("");
  return `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}`;
}

/** Builds the announcements for the cards and lanes on screen now. */
export function makeAnnouncements(cards: readonly Card[], columns: readonly Column[], moves: readonly Move[]): Announcements {
  const cardOf = (id: unknown) => cards.find((c) => c.application_id === Number(id));
  const laneName = (key: unknown) => columns.find((c) => c.key === String(key))?.label ?? String(key);
  const homeName = (card: Card) => laneName(columnOf(columns, card));
  const isHome = (card: Card, key: unknown) => columnOf(columns, card) === String(key);

  return {
    onDragStart({ active }) {
      const card = cardOf(active.id);
      if (!card) return undefined;
      const targets = allowedLanes(card, columns, moves).map(laneName);
      const where = targets.length ? `It can go to ${list(targets)}.` : "It has no lane to go to.";
      return `Picked up ${card.label}, from ${homeName(card)}. ${where}`;
    },
    onDragOver({ active, over }) {
      const card = cardOf(active.id);
      if (!card) return undefined;
      if (!over) return `${card.label} is not over a lane.`;
      if (isHome(card, over.id)) return `${card.label} is over ${laneName(over.id)}, where it started. Dropping it here changes nothing.`;
      return `${card.label} is over ${laneName(over.id)}.`;
    },
    onDragEnd({ active, over }) {
      const card = cardOf(active.id);
      if (!card) return undefined;
      if (!over) return `${card.label} was dropped outside the lanes. It stays in ${homeName(card)}.`;
      if (isHome(card, over.id)) return `${card.label} was dropped in ${laneName(over.id)}. Nothing changed.`;
      return `${card.label} was dropped in ${laneName(over.id)}.`;
    },
    onDragCancel({ active }) {
      const card = cardOf(active.id);
      return card ? `Move cancelled. ${card.label} stays in ${homeName(card)}.` : undefined;
    },
  };
}
