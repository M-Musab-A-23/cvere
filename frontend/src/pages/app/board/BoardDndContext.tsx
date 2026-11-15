import { DndContext, DragOverlay, type DragEndEvent, type DragStartEvent } from "@dnd-kit/core";
import { useReducedMotion } from "motion/react";
import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";
import { duration } from "../../../motion";
import { instructions, makeAnnouncements } from "./announcements";
import { BoardCardView } from "./BoardCardView";
import { laneCollision, useBoardSensors } from "./dnd";
import { allowedLanes } from "./moves";
import type { Card, Column, Move } from "./types";

type DragState = {
  /** The card being dragged, or null. */
  dragging: Card | null;
  /** The lanes the dragged card may be dropped in. */
  targets: readonly string[];
};

const Ctx = createContext<DragState>({ dragging: null, targets: [] });

/** What the lanes need to know while a card is in the air. */
export const useDragState = () => useContext(Ctx);

type Props = {
  cards: readonly Card[];
  columns: readonly Column[];
  moves: readonly Move[];
  /** A card was dropped in a lane. The caller decides whether the server has such a move. */
  onDrop: (card: Card, laneKey: string) => void;
  children: ReactNode;
};

// The motion spec's out curve, as the string the drop animation takes.
const DROP_EASING = "cubic-bezier(0.22, 1, 0.36, 1)";

/** The drag and drop context of the board: the sensors, the lane collision, the card that follows
 *  the pointer, and which lanes accept the card being dragged. */
export function BoardDndContext({ cards, columns, moves, onDrop, children }: Props) {
  const sensors = useBoardSensors();
  const reduce = useReducedMotion();
  const [dragging, setDragging] = useState<Card | null>(null);
  const byId = useMemo(() => new Map(cards.map((c) => [c.application_id, c])), [cards]);
  const targets = useMemo(() => (dragging ? allowedLanes(dragging, columns, moves) : []), [dragging, columns, moves]);
  const state = useMemo(() => ({ dragging, targets }), [dragging, targets]);
  const accessibility = useMemo(
    () => ({ announcements: makeAnnouncements(cards, columns, moves), screenReaderInstructions: instructions }),
    [cards, columns, moves]
  );

  const onDragStart = useCallback(({ active }: DragStartEvent) => setDragging(byId.get(Number(active.id)) ?? null), [byId]);
  const onDragEnd = useCallback(
    ({ active, over }: DragEndEvent) => {
      const card = byId.get(Number(active.id));
      setDragging(null);
      if (card && over) onDrop(card, String(over.id));
    },
    [byId, onDrop]
  );
  const onDragCancel = useCallback(() => setDragging(null), []);

  return (
    <DndContext
      sensors={sensors}
      accessibility={accessibility}
      collisionDetection={laneCollision}
      onDragStart={onDragStart}
      onDragEnd={onDragEnd}
      onDragCancel={onDragCancel}
    >
      <Ctx.Provider value={state}>{children}</Ctx.Provider>
      <DragOverlay dropAnimation={reduce ? null : { duration: duration.base * 1000, easing: DROP_EASING }}>
        {dragging ? <BoardCardView card={dragging} overlay /> : null}
      </DragOverlay>
    </DndContext>
  );
}
