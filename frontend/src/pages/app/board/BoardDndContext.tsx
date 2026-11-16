import { DndContext, DragOverlay, type DragEndEvent, type DragMoveEvent, type DragOverEvent, type DragStartEvent } from "@dnd-kit/core";
import { useReducedMotion } from "motion/react";
import { createPortal } from "react-dom";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { duration } from "../../../motion";
import { instructions, makeAnnouncements } from "./announcements";
import { DragOverlayCard } from "./DragOverlayCard";
import { holdEarlyArrows, laneCollision, useBoardSensors } from "./dnd";
import type { Card, Column, Move } from "./types";

type DragState = {
  /** The card being dragged, or null. */
  dragging: Card | null;
  /** The server's moves, which decide whether a lane takes the card. */
  moves: readonly Move[];
  /** The name of the lane the dragged card came from, or null. */
  sourceLabel: string | null;
};

const Ctx = createContext<DragState>({ dragging: null, moves: [], sourceLabel: null });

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

/** Near the left or right edge of the lanes, a dragged card scrolls them, so Interview and Decision
 *  can be reached on a narrow panel. The lanes scroll sideways only; each lane scrolls by itself. */
export const AUTO_SCROLL = { threshold: { x: 0.15, y: 0.1 }, acceleration: 14 } as const;

// The motion spec's out curve, as the string the drop animation takes.
const DROP_EASING = "cubic-bezier(0.22, 1, 0.36, 1)";

/** The drag and drop context of the board: the sensors, the lane collision, the card that follows
 *  the pointer, and which lanes accept the card being dragged. */
export function BoardDndContext({ cards, columns, moves, onDrop, children }: Props) {
  const sensors = useBoardSensors();
  const reduce = useReducedMotion();
  const [dragging, setDragging] = useState<Card | null>(null);
  const [overKey, setOverKey] = useState<string | null>(null);
  const byId = useMemo(() => new Map(cards.map((c) => [c.application_id, c])), [cards]);
  // The grabbing cursor everywhere while a card is in the air.
  useEffect(() => {
    if (!dragging) return;
    document.documentElement.classList.add("board-dragging");
    return () => document.documentElement.classList.remove("board-dragging");
  }, [dragging]);
  const state = useMemo(() => {
    const source = dragging ? columns.find((c) => c.stages.includes(dragging.stage)) : undefined;
    return { dragging, moves, sourceLabel: source?.label ?? null };
  }, [dragging, moves, columns]);
  const accessibility = useMemo(
    () => ({ announcements: makeAnnouncements(cards, columns, moves), screenReaderInstructions: instructions }),
    [cards, columns, moves]
  );

  const onDragStart = useCallback(
    ({ active, activatorEvent }: DragStartEvent) => {
      // A pickup with the keyboard: an arrow pressed at once is held until the sensor listens.
      if (typeof KeyboardEvent !== "undefined" && activatorEvent instanceof KeyboardEvent) holdEarlyArrows();
      setDragging(byId.get(Number(active.id)) ?? null);
    },
    [byId]
  );
  // The library reports a lane that was left for no lane only with the move events, so the chip
  // reads both.
  const onDragOver = useCallback(({ over }: DragOverEvent | DragMoveEvent) => setOverKey(over ? String(over.id) : null), []);
  const onDragEnd = useCallback(
    ({ active, over }: DragEndEvent) => {
      const card = byId.get(Number(active.id));
      setDragging(null);
      setOverKey(null);
      if (card && over) onDrop(card, String(over.id));
    },
    [byId, onDrop]
  );
  const onDragCancel = useCallback(() => {
    setDragging(null);
    setOverKey(null);
  }, []);

  return (
    <DndContext
      sensors={sensors}
      accessibility={accessibility}
      collisionDetection={laneCollision}
      autoScroll={AUTO_SCROLL}
      onDragStart={onDragStart}
      onDragOver={onDragOver}
      onDragMove={onDragOver}
      onDragEnd={onDragEnd}
      onDragCancel={onDragCancel}
    >
      <Ctx.Provider value={state}>{children}</Ctx.Provider>
      {/* In the body, not in the panel: the panel's backdrop filter would make the overlay's fixed
          position relative to the panel, and the card would sit away from the pointer and be clipped. */}
      {createPortal(
        <DragOverlay className="ds" dropAnimation={reduce ? null : { duration: duration.base * 1000, easing: DROP_EASING }}>
          {dragging ? <DragOverlayCard card={dragging} overKey={overKey} columns={columns} moves={moves} /> : null}
        </DragOverlay>,
        document.body
      )}
    </DndContext>
  );
}
