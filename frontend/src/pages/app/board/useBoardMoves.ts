import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api } from "../../../api.js";
import { useToast } from "../../../components/ui/Toast";
import { moveFor } from "./helpers";
import { askForReason } from "./moves";
import type { BoardData, Card, Move } from "./types";

/** The moves of one board. A card moves at once on the page; the decision is sent to the server in
 *  the background, and if the server refuses, the card goes back and a toast says why. Nothing
 *  moves unless a person drops a card or chooses a lane: there are no automatic moves. */
export function useBoardMoves(data: BoardData) {
  const toast = useToast();
  // application id -> the stage shown, until the server's own data replaces it
  const [edits, setEdits] = useState<Record<number, string>>({});
  const sending = useRef(new Set<number>());

  useEffect(() => setEdits({}), [data]);

  const cards = useMemo<Card[]>(
    () => data.cards.map((c) => (edits[c.application_id] ? { ...c, stage: edits[c.application_id] } : c)),
    [data.cards, edits]
  );
  const laneLabel = useCallback((key: string) => data.columns.find((c) => c.key === key)?.label ?? key, [data.columns]);

  /** Moves the card on the page, asks the server, and puts the card back if the server says no.
   *  Resolves to the server's message when the move failed, or null when it worked. */
  const perform = useCallback(
    async (card: Card, move: Move, reason?: string): Promise<string | null> => {
      const id = card.application_id;
      sending.current.add(id);
      setEdits((e) => ({ ...e, [id]: move.to }));
      try {
        await api.decide(id, move.decision, reason);
        toast.show({ message: `${card.label} moved to ${laneLabel(move.to)}.` });
        return null;
      } catch (err) {
        const message = (err as Error).message;
        setEdits((e) => ({ ...e, [id]: card.stage }));
        toast.show({ tone: "danger", message: `${card.label} was not moved: ${message}` });
        return message;
      } finally {
        sending.current.delete(id);
      }
    },
    [toast, laneLabel]
  );

  /** A person dropped the card in a lane, or chose it from the menu. Does nothing when the server
   *  has no such move, or when the card is still being sent. */
  const request = useCallback(
    (card: Card, laneKey: string) => {
      const move = moveFor(data.moves, card, laneKey);
      if (!move || sending.current.has(card.application_id)) return;
      // A move that needs a reason is sent from the reason dialog, not from here.
      if (askForReason(move, card)) return;
      void perform(card, move);
    },
    [data.moves, perform]
  );

  return { cards, request };
}
