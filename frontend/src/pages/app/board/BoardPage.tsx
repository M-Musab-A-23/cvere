import { useMemo, useState } from "react";
import { useParams } from "react-router-dom";
import { api } from "../../../api.js";
import { EmptyState } from "../../../components/ui/EmptyState";
import { ReasonModal } from "../../../components/ui/Modal";
import useLoad from "../../../utils/useLoad.js";
import { BoardDndContext } from "./BoardDndContext";
import { BoardError } from "./BoardError";
import { BoardHeader } from "./BoardHeader";
import { BoardSkeleton } from "./BoardSkeleton";
import { DraggableCard } from "./DraggableCard";
import { DroppableLane } from "./DroppableLane";
import { reasonPrompt } from "./moves";
import { NO_FILTERS, applyFilters, columnOf, filtersActive, sortCards, type Filters } from "./helpers";
import type { BoardData } from "./types";
import { useBoardMoves } from "./useBoardMoves";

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
  const { cards: current, request, pending, busy, reasonError, confirmReason, cancelReason } = useBoardMoves(data);
  const prompt = pending ? reasonPrompt(pending.move, pending.card) : null;
  const [filters, setFilters] = useState<Filters>(NO_FILTERS);
  const visible = useMemo(() => applyFilters(current, filters), [current, filters]);

  return (
    <div className="flex min-h-0 min-w-0 flex-1 flex-col gap-ds-md">
      <BoardHeader jobId={data.job.id} title={data.job.title} status={data.job.status} filters={filters} onFilters={setFilters} />
      {current.length === 0 ? (
        <EmptyState icon="board" title="No applications yet">
          Candidates appear here as they apply. Each one starts in the lane of its stage.
        </EmptyState>
      ) : (
        <BoardDndContext cards={current} columns={data.columns} moves={data.moves} onDrop={request}>
          <div
            role="region"
            aria-label="Pipeline lanes"
            tabIndex={0}
            className="focus-ring flex min-h-[360px] min-w-0 flex-1 gap-ds-sm overflow-x-auto pb-2"
          >
            {data.columns.map((column) => {
              const cards = sortCards(visible.filter((c) => columnOf(data.columns, c) === column.key));
              return (
                <DroppableLane key={column.key} column={column} count={cards.length} filtered={filtersActive(filters)}>
                  {cards.map((card) => (
                    <li key={card.application_id}>
                      <DraggableCard card={card} subLabel={column.sub_labels?.[card.stage]} />
                    </li>
                  ))}
                </DroppableLane>
              );
            })}
          </div>
        </BoardDndContext>
      )}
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
