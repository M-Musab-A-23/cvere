import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useReducedMotion } from "motion/react";
import { useParams } from "react-router-dom";
import { api } from "../../../api.js";
import { EmptyState } from "../../../components/ui/EmptyState";
import { ReasonModal } from "../../../components/ui/Modal";
import useLoad from "../../../utils/useLoad.js";
import { BoardDndContext } from "./BoardDndContext";
import { BoardError } from "./BoardError";
import { BoardHeader } from "./BoardHeader";
import { BoardSkeleton } from "./BoardSkeleton";
import { ConsiderWithGaps } from "./ConsiderWithGaps";
import { DraggableCard } from "./DraggableCard";
import { DroppableLane } from "./DroppableLane";
import { laneChoices, reasonPrompt } from "./moves";
import { NO_FILTERS, applyFilters, columnOf, filtersActive, sortCards, type Filters } from "./helpers";
import type { BoardData, Card } from "./types";
import { useBoardMoves } from "./useBoardMoves";

/** How long a moved card keeps its outline. */
export const FLASH_MS = 1200;

/** /app/jobs/:jobId/board: every application of one job as a card in the lane of its stage. */
export default function BoardPage() {
  const { jobId = "" } = useParams();
  const { data, error, loading, retry } = useLoad<BoardData>(() => api.board(jobId) as Promise<BoardData>, [jobId]);
  if (!data) {
    return (
      <div className="flex min-h-0 flex-1 flex-col gap-ds-md">
        {error && !loading ? <BoardError message={error.message} onRetry={retry} /> : <BoardSkeleton />}
      </div>
    );
  }
  return <BoardView key={data.job.id} data={data} />;
}

function BoardView({ data }: { data: BoardData }) {
  const { cards: current, landed, request, pending, busy, reasonError, confirmReason, cancelReason } = useBoardMoves(data);
  const refocus = useRef<number | null>(null);
  const reduce = useReducedMotion();
  const [flashId, setFlashId] = useState<number | null>(null);
  const prompt = pending ? reasonPrompt(pending.move, pending.card) : null;
  const [filters, setFilters] = useState<Filters>(NO_FILTERS);
  const visible = useMemo(() => applyFilters(current, filters), [current, filters]);

  // A moved card is a new element in another lane. Give it focus again so a keyboard user is not
  // dropped back at the top of the page.
  const move = useCallback(
    (card: Card, laneKey: string) => {
      refocus.current = card.application_id;
      request(card, laneKey);
    },
    [request]
  );
  useEffect(() => {
    if (refocus.current === null) return;
    document.querySelector<HTMLElement>(`[data-card-id="${refocus.current}"]`)?.focus();
    refocus.current = null;
  }, [current]);

  // The moved card is in a new lane, maybe out of sight to the side: bring it into view.
  useEffect(() => {
    if (!landed) return;
    const el = document.querySelector<HTMLElement>(`[data-card-id="${landed.id}"]`);
    el?.scrollIntoView?.({ behavior: reduce ? "auto" : "smooth", block: "nearest", inline: "nearest" });
    // A card that went back after a refusal is shown, not celebrated: no outline.
    if (landed.rolledBack) {
      setFlashId(null);
      return;
    }
    // A short accent outline on the card, about a second and a bit, then it goes.
    setFlashId(landed.id);
    const timer = window.setTimeout(() => setFlashId(null), FLASH_MS);
    return () => window.clearTimeout(timer);
  }, [landed, reduce]);

  return (
    <div className="flex min-h-0 min-w-0 flex-1 flex-col gap-ds-md">
      <BoardHeader jobId={data.job.id} title={data.job.title} status={data.job.status} filters={filters} onFilters={setFilters} />
      {current.length === 0 ? (
        <EmptyState icon="board" title="No applications yet">
          Candidates appear here as they apply. Each one starts in the lane of its stage.
        </EmptyState>
      ) : (
        <BoardDndContext cards={current} columns={data.columns} moves={data.moves} onDrop={move}>
          <div
            role="region"
            aria-label="Pipeline lanes"
            tabIndex={0}
            className="focus-ring relative flex min-h-[max(360px,calc(100dvh-312px))] min-w-0 flex-1 gap-ds-sm overflow-x-auto pb-2"
          >
            {data.columns.map((column) => {
              const cards = sortCards(visible.filter((c) => columnOf(data.columns, c) === column.key));
              return (
                <DroppableLane key={column.key} column={column} count={cards.length} filtered={filtersActive(filters)}>
                  {cards.map((card) => (
                    <li key={card.application_id}>
                      <DraggableCard
                        card={card}
                        flash={flashId === card.application_id}
                        subLabel={column.sub_labels?.[card.stage]}
                        choices={laneChoices(card, data.columns, data.moves)}
                        onMove={(laneKey) => move(card, laneKey)}
                      />
                    </li>
                  ))}
                </DroppableLane>
              );
            })}
          </div>
        </BoardDndContext>
      )}
      <ConsiderWithGaps cards={current} />
      <ReasonModal
        open={pending !== null}
        title={prompt?.title ?? ""}
        warning={prompt?.warning}
        confirmLabel={prompt?.confirmLabel ?? "Confirm"}
        minLength={data.min_reason}
        busy={busy}
        error={reasonError ?? undefined}
        onConfirm={confirmReason}
        onCancel={cancelReason}
      />
    </div>
  );
}
