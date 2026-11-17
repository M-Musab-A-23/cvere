import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../../../api.js";
import { useToast } from "../../../components/ui/Toast";
import type { Card, Decision, Move } from "../board/types";
import { askForReason, undoFor } from "../board/moves";
import { stageLabel } from "../../../utils/stages";
import { ACTION_LABELS } from "./constants";

type Input = {
  applicationId: string;
  label: string;
  stage: string | undefined;
  /** What the board knows about the candidate; `suggested` decides whether a shortlist needs a reason. */
  card: Pick<Card, "suggested"> | undefined;
  moves: readonly Move[];
  /** Called after the server accepted a decision, so the page can read its data again. */
  onDone: () => void;
};

/** A stage change made from the candidate page, with the same rules as the board: only the moves
 *  the server lists for the stage, a written reason for a rejection and for anything that goes
 *  against the suggestion, and a toast with Undo afterwards. Nothing is sent without a click. */
export function useCandidateDecision({ applicationId, label, stage, card, moves, onDone }: Input) {
  const toast = useToast();
  const [pending, setPending] = useState<Move | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const requestRef = useRef<(decision: Decision, from?: string) => void>(() => undefined);

  const send = useCallback(
    async (move: Move, reason?: string): Promise<string | null> => {
      try {
        await api.decide(applicationId, move.decision, reason);
        const undo = undoFor(moves, move);
        toast.show({
          message: `${label}: ${ACTION_LABELS[move.decision].toLowerCase()} recorded.`,
          actionLabel: undo ? "Undo" : undefined,
          onAction: undo ? () => requestRef.current(undo.decision, move.to) : undefined,
        });
        onDone();
        return null;
      } catch (err) {
        return (err as Error).message;
      }
    },
    [applicationId, label, moves, toast, onDone]
  );

  /** A person chose an action. Opens the reason dialog when one is needed, otherwise sends it. */
  const request = useCallback(
    (decision: Decision, from: string | undefined = stage) => {
      setNotice(null);
      setError(null);
      const move = moves.find((m) => m.decision === decision && m.from === from);
      if (!move) {
        setNotice(`${ACTION_LABELS[decision]} is not possible while the candidate is ${from ? stageLabel(from).toLowerCase() : "in another stage"}.`);
        return;
      }
      if (askForReason(move, { suggested: Boolean(card?.suggested) })) {
        setPending(move);
        return;
      }
      void send(move).then((failure) => failure && setNotice(failure));
    },
    [moves, stage, card, send]
  );
  useEffect(() => {
    requestRef.current = request;
  }, [request]);

  const confirm = useCallback(
    async (reason: string) => {
      if (!pending) return;
      setBusy(true);
      setError(null);
      const failure = await send(pending, reason);
      setBusy(false);
      if (failure === null) setPending(null);
      else setError(failure);
    },
    [pending, send]
  );

  const cancel = useCallback(() => {
    if (!busy) setPending(null);
  }, [busy]);

  return { request, pending, busy, error, notice, confirm, cancel, clearNotice: () => setNotice(null) };
}
