import {
  DndContext,
  DragOverlay,
  PointerSensor,
  useDraggable,
  useDroppable,
  useSensor,
  useSensors,
} from "@dnd-kit/core";
import { useCallback, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Icon } from "../../../components/ui/Icon.tsx";
import Alert from "../../../components/Alert.jsx";
import Button from "../../../components/Button.jsx";
import { Loading } from "../../../components/Spinner.jsx";
import { api } from "../../../api.js";
import useLoad from "../../../utils/useLoad.js";
import DecisionModal from "../ranking/DecisionModal.jsx";
import { ConsiderWithGaps } from "../ranking/RankingTab.jsx";
import { TIERS } from "../ranking/helpers.js";
import {
  FLAG_LABELS,
  FLAG_SHORT,
  NO_FILTERS,
  applyFilters,
  columnOf,
  filtersActive,
  moveFor,
  needsReason,
  setStage,
  sortCards,
  validTargets,
} from "./helpers.js";

const TIER_TONES = {
  strong_match: "ok",
  possible_match: "info",
  insufficient_evidence: "warn",
  unlikely_match: "",
};

function CardBody({ card, columns, moves, onMove, subLabel }) {
  const targets = columns.filter((c) => !c.disabled && moveFor(moves, card, c.key));
  return (
    <>
      <div className="board-card__top">
        <Link
          to={`/recruiter/applications/${card.application_id}`}
          className="board-card__label"
          draggable={false}
        >
          {card.label}
        </Link>
        {card.suggested && <span className="badge badge--info">Suggested</span>}
        {subLabel && <span className={`badge ${card.stage === "interviewed" ? "badge--ok" : "badge--info"}`}>{subLabel}</span>}
      </div>
      <div className="board-card__chips">
        {card.tier ? (
          <span className={`badge ${TIER_TONES[card.tier] ? `badge--${TIER_TONES[card.tier]}` : ""}`.trim()}>
            {TIERS[card.tier] ?? card.tier}
          </span>
        ) : (
          <span className="badge">Not assessed</span>
        )}
        {card.flags.map((flag) => (
          <span key={flag} className="badge badge--warn" title={FLAG_LABELS[flag] ?? flag} aria-label={FLAG_LABELS[flag] ?? flag}>
            <Icon name="flag" className="icon-inline" /> {FLAG_SHORT[flag] ?? flag}
          </span>
        ))}
      </div>
      <dl className="board-card__scores">
        <div>
          <dt>Fit</dt>
          <dd>{card.fit_adjusted == null ? "–" : Math.round(card.fit_adjusted)}</dd>
        </div>
        <div>
          <dt>Coverage</dt>
          <dd>{card.coverage == null ? "–" : `${Math.round(card.coverage * 100)}%`}</dd>
        </div>
        <div>
          <dt>Notes</dt>
          <dd aria-label={`${card.note_count} notes`}>{card.note_count}</dd>
        </div>
      </dl>
      {targets.length > 0 && (
        <select
          className="board-card__move"
          aria-label={`Move ${card.label}`}
          value=""
          onChange={(e) => e.target.value && onMove(card, e.target.value)}
          onPointerDown={(e) => e.stopPropagation()}
        >
          <option value="">Move to…</option>
          {columns
            .filter((c) => !c.disabled && c.droppable !== false)
            .map((c) => {
              const allowed = Boolean(moveFor(moves, card, c.key));
              return (
                <option key={c.key} value={c.key} disabled={!allowed}>
                  {c.label}
                </option>
              );
            })}
        </select>
      )}
    </>
  );
}

function DraggableCard({ card, columns, moves, onMove, subLabel }) {
  const { attributes, listeners, setNodeRef, isDragging } = useDraggable({ id: card.application_id });
  // The list item stays a list item; the card inside it is the draggable group.
  return (
    <li className="board-col__item">
      <div
        ref={setNodeRef}
        className={`board-card ${isDragging ? "board-card--dragging" : ""}`.trim()}
        data-testid={`card-${card.application_id}`}
        {...attributes}
        {...listeners}
        tabIndex={-1}
        role="group"
        aria-label={card.label}
      >
        <CardBody card={card} columns={columns} moves={moves} onMove={onMove} subLabel={subLabel} />
      </div>
    </li>
  );
}

function Column({ column, cards, dragging, valid, columns, moves, onMove }) {
  const { setNodeRef, isOver } = useDroppable({ id: column.key, disabled: Boolean(dragging) && !valid });
  const refused = Boolean(dragging) && !valid && !(columnOf(columns, dragging) === column.key);
  const className = [
    "board-col",
    column.disabled && "board-col--future",
    refused && "board-col--refused",
    dragging && valid && "board-col--valid",
    isOver && valid && "board-col--over",
  ]
    .filter(Boolean)
    .join(" ");
  return (
    <section
      ref={setNodeRef}
      className={className}
      aria-label={column.label}
      aria-disabled={column.disabled || refused ? "true" : undefined}
      data-testid={`column-${column.key}`}
    >
      <header className="board-col__head">
        <h2>{column.label}</h2>
        <span className="badge">{cards.length}</span>
      </header>
      {(column.disabled || column.note) && <p className="muted board-col__note">{column.note ?? "Coming later"}</p>}
      {refused && <p className="board-col__refuse">Not allowed from here</p>}
      <ul className="board-col__cards">
        {cards.map((card) => (
          <DraggableCard
            key={card.application_id}
            card={card}
            columns={columns}
            moves={moves}
            onMove={onMove}
            subLabel={column.sub_labels?.[card.stage]}
          />
        ))}
      </ul>
    </section>
  );
}

function Filters({ filters, onChange }) {
  const set = (patch) => onChange({ ...filters, ...patch });
  return (
    <div className="filters" role="search" aria-label="Filter the board">
      <label>
        Tier
        <select value={filters.tier} onChange={(e) => set({ tier: e.target.value })}>
          <option value="">All tiers</option>
          {Object.entries(TIERS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </label>
      <label>
        Flag
        <select value={filters.flag} onChange={(e) => set({ flag: e.target.value })}>
          <option value="">Any flag</option>
          {Object.entries(FLAG_LABELS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </label>
      <label className="check-inline">
        <input type="checkbox" checked={filters.suggestedOnly} onChange={(e) => set({ suggestedOnly: e.target.checked })} />{" "}
        Suggested only
      </label>
      <label>
        Search
        <input
          type="search"
          placeholder="CV-000012"
          value={filters.search}
          onChange={(e) => set({ search: e.target.value })}
        />
      </label>
      {filtersActive(filters) && (
        <Button variant="secondary" small onClick={() => onChange(NO_FILTERS)}>
          Clear filters
        </Button>
      )}
    </div>
  );
}

export default function Board() {
  const { jobId } = useParams();
  const { data, error, loading } = useLoad(() => api.board(jobId), [jobId]);
  return <BoardView jobId={jobId} data={data} error={error} loading={loading} />;
}

// The board itself. Cards live in local state so a move shows at once; a failed call puts the
// card back where it was.
export function BoardView({ jobId, data, error, loading }) {
  const [edits, setEdits] = useState({}); // application id -> stage chosen but not yet confirmed
  const [filters, setFilters] = useState(NO_FILTERS);
  const [dragging, setDragging] = useState(null);
  const [pending, setPending] = useState(null); // { card, move } waiting for a reason
  const [moveError, setMoveError] = useState(null);
  const [notice, setNotice] = useState(null);
  const [busy, setBusy] = useState(false);
  const sensors = useSensors(useSensor(PointerSensor, { activationConstraint: { distance: 6 } }));

  const columns = data?.columns ?? [];
  const moves = data?.moves ?? [];
  const cards = useMemo(
    () => (data?.cards ?? []).map((c) => (edits[c.application_id] ? { ...c, stage: edits[c.application_id] } : c)),
    [data, edits]
  );
  const visible = useMemo(() => applyFilters(cards, filters), [cards, filters]);
  const byId = useMemo(() => new Map(cards.map((c) => [c.application_id, c])), [cards]);

  // Make the move at once, ask the server, and undo it on an error.
  const perform = useCallback(
    async (card, move, reason) => {
      const before = card.stage;
      setMoveError(null);
      setNotice(null);
      setEdits((e) => ({ ...e, [card.application_id]: move.to }));
      try {
        await api.decide(card.application_id, move.decision, reason);
        setNotice(`${card.label} moved to ${columns.find((c) => c.key === move.to)?.label ?? move.to}.`);
      } catch (err) {
        setEdits((e) => ({ ...e, [card.application_id]: before }));
        setMoveError(`${card.label} was not moved: ${err.message}`);
      }
    },
    [columns]
  );

  const request = useCallback(
    (card, targetKey) => {
      const move = moveFor(moves, card, targetKey);
      if (!move) return;
      if (needsReason(move, card)) {
        setPending({ card, move });
      } else {
        perform(card, move);
      }
    },
    [moves, perform]
  );

  async function confirmReason(reason) {
    const { card, move } = pending;
    setBusy(true);
    await perform(card, move, reason);
    setBusy(false);
    setPending(null);
  }

  function onDragStart({ active }) {
    setDragging(byId.get(active.id) ?? null);
  }
  function onDragEnd({ active, over }) {
    const card = byId.get(active.id);
    setDragging(null);
    if (card && over) request(card, over.id);
  }

  if (loading && !data) return <Loading />;
  if (error && !data) return <Alert variant="error">{error.message}</Alert>;
  const targets = dragging ? validTargets(moves, columns, dragging) : [];

  return (
    <div className="stack board">
      <p>
        <Link to="/recruiter/jobs" className="link-icon">
          <Icon name="arrow-left" />
          All jobs
        </Link>
      </p>
      <div className="page-head">
        <div>
          <h1>{data.job.title}</h1>
          <p className="muted">Pipeline board</p>
        </div>
        <div className="btn-row">
          <Button to={`/recruiter/jobs/${jobId}`} variant="secondary" small>
            Job and rubric
          </Button>
          <Button to={`/recruiter/jobs/${jobId}?tab=ranking`} variant="secondary" small>
            Ranking
          </Button>
        </div>
      </div>
      {moveError && <Alert variant="error">{moveError}</Alert>}
      {notice && <Alert variant="success">{notice}</Alert>}
      <Filters filters={filters} onChange={setFilters} />
      {cards.length === 0 && <p className="muted">No applications yet.</p>}
      <DndContext
        sensors={sensors}
        onDragStart={onDragStart}
        onDragEnd={onDragEnd}
        onDragCancel={() => setDragging(null)}
      >
        <div className="board-cols">
          {columns.map((column) => (
            <Column
              key={column.key}
              column={column}
              cards={sortCards(visible.filter((c) => columnOf(columns, c) === column.key))}
              dragging={dragging}
              valid={targets.includes(column.key)}
              columns={columns}
              moves={moves}
              onMove={request}
            />
          ))}
        </div>
        <ConsiderWithGaps items={cards} />
        <DragOverlay>
          {dragging ? (
            <div className="board-card board-card--overlay" data-testid="drag-overlay">
              <CardBody card={dragging} columns={[]} moves={[]} onMove={() => {}} />
            </div>
          ) : null}
        </DragOverlay>
      </DndContext>
      {pending && (
        <DecisionModal
          decision={pending.move.decision}
          items={[pending.card]}
          busy={busy}
          error={null}
          onCancel={() => setPending(null)}
          onConfirm={confirmReason}
        />
      )}
    </div>
  );
}
