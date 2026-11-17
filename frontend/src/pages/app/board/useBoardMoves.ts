import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api } from "../../../api.js";
import { useToast } from "../../../components/ui/Toast";
import { moveFor } from "./helpers";
import { movedMessage } from "./messages";
import { askForReason, undoFor } from "./moves";
import type { BoardData, Card, Move } from "./types";

/** A move waiting for the reason a person has to write first. */
export type PendingMove = { card: Card; move: Move };

/** The card a move last touched. seq changes with every move, so the same card moved twice is seen.
 *  rolledBack is true when the server refused and the card went back where it was. */
export type Landed = { id: number; seq: number; rolledBack?: boolean };

/** The moves of one board. A card moves at once on the page; the decision is sent to the server in
 *  the background, and if the server refuses, the card goes back and a toast says why. Nothing
 *  moves unless a person drops a card or chooses a lane: there are no automatic moves. */
export function useBoardMoves(data: BoardData) {
  const toast = useToast();
  // application id -> the stage shown, until the server's own data replaces it
  const [edits, setEdits] = useState<Record<number, string>>({});
  const sending = useRef(new Set<number>());
  // The toast's Undo runs later, so it reads the latest request through a ref.
  const requestRef = useRef<(card: Card, laneKey: string) => void>(() => {});
  const [landed, setLanded] = useState<Landed | null>(null);
  const seq = useRef(0);
  const [pending, setPending] = useState<PendingMove | null>(null);
  const [busy, setBusy] = useState(false);
  const [reasonError, setReasonError] = useState<string | null>(null);

  // New data from the server replaces the moves shown so far. The reset happens in the render that
  // brings the data, not in an effect after it: an effect could run after a card that was dropped
  // at once had already moved, and would put that card back.
  const [editsFor, setEditsFor] = useState(data);
  if (editsFor !== data) {
    setEditsFor(data);
    setEdits({});
  }

  const cards = useMemo<Card[]>(
    () => data.cards.map((c) => (edits[c.application_id] ? { ...c, stage: edits[c.application_id] } : c)),
    [data.cards, edits]
  );
  const laneLabel = useCallback((key: string) => data.columns.find((c) => c.key === key)?.label ?? key, [data.columns]);
  // A move's from is a stage; the lane that holds it is what a person knows.
  const stageLane = useCallback(
    (stage: string) => data.columns.find((c) => c.stages.includes(stage))?.label ?? stage,
    [data.columns]
  );

  /** Moves the card on the page, asks the server, and puts the card back if the server says no.
   *  Resolves to the server's message when the move failed, or null when it worked. */
  const perform = useCallback(
    async (card: Card, move: Move, reason?: string): Promise<string | null> => {
      const id = card.application_id;
      sending.current.add(id);
      setEdits((e) => ({ ...e, [id]: move.to }));
      setLanded({ id, seq: ++seq.current });
      try {
        await api.decide(id, move.decision, reason);
        // Shortlist is taken back with undo and reject with undo_reject, the same endpoints the
        // menu uses, so the toast offers exactly what the server allows. Undoing a rejection asks
        // for its reason again. An undo itself has no Undo.
        const undo = undoFor(data.moves, move);
        toast.show({
          message: movedMessage(card.label, stageLane(move.from), laneLabel(move.to)),
          actionLabel: undo ? "Undo" : undefined,
          onAction: undo ? () => requestRef.current({ ...card, stage: move.to }, move.from) : undefined,
        });
        return null;
      } catch (err) {
        const message = (err as Error).message;
        setEdits((e) => ({ ...e, [id]: card.stage }));
        setLanded({ id, seq: ++seq.current, rolledBack: true });
        toast.show({ tone: "danger", message: `${card.label} was not moved: ${message}` });
        return message;
      } finally {
        sending.current.delete(id);
      }
    },
    [toast, laneLabel, stageLane, data.moves]
  );

  /** A person dropped the card in a lane, or chose it from the menu. Does nothing when the server
   *  has no such move, or when the card is still being sent. */
  const request = useCallback(
    (card: Card, laneKey: string) => {
      const move = moveFor(data.moves, card, laneKey);
      if (!move || sending.current.has(card.application_id)) return;
      // The card stays where it is until the reason is confirmed; cancelling leaves it there.
      if (askForReason(move, card)) {
        setReasonError(null);
        setPending({ card, move });
        return;
      }
      void perform(card, move);
    },
    [data.moves, perform]
  );

  useEffect(() => {
    requestRef.current = request;
  }, [request]);

  /** The reason was written and confirmed: move the card and send it with the decision. */
  const confirmReason = useCallback(
    async (reason: string) => {
      if (!pending) return;
      setBusy(true);
      setReasonError(null);
      const failure = await perform(pending.card, pending.move, reason);
      setBusy(false);
      if (failure === null) setPending(null);
      else setReasonError(failure);
    },
    [pending, perform]
  );

  /** Close the reason dialog without moving the card. */
  const cancelReason = useCallback(() => {
    if (!busy) setPending(null);
  }, [busy]);

  return { cards, landed, request, pending, busy, reasonError, confirmReason, cancelReason };
}
