import { BoardCardView } from "./BoardCardView";
import { chipFor } from "./chip";
import { MoveChip } from "./MoveChip";
import type { Card, Column, Move } from "./types";

type Props = {
  card: Card;
  /** The key of the lane under the card, or null. */
  overKey: string | null;
  columns: readonly Column[];
  moves: readonly Move[];
};

/** The copy of a card that follows the pointer, with a chip that says where it would go. */
export function DragOverlayCard({ card, overKey, columns, moves }: Props) {
  return <BoardCardView card={card} overlay chip={<MoveChip chip={chipFor(card, overKey, columns, moves)} />} />;
}
