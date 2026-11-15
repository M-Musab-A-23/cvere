// A board response shaped like the server's, for the tests. Columns and moves copy
// backend/app/routers/board.py and backend/app/shortlist_service.py.
import type { BoardData, Card, Column, Move } from "./types";

export const COLUMNS: Column[] = [
  { key: "applied", label: "Applied", stages: ["applied"], disabled: false },
  { key: "screened", label: "Screened", stages: ["screened"], disabled: false },
  { key: "shortlisted", label: "Shortlisted", stages: ["shortlisted"], disabled: false },
  { key: "rejected", label: "Rejected", stages: ["rejected"], disabled: false },
  {
    key: "interview",
    label: "Interview",
    stages: ["interview_scheduled", "interviewed"],
    disabled: false,
    droppable: false,
    sub_labels: { interview_scheduled: "Scheduled", interviewed: "Interviewed" },
    note: "Candidates move here when they book an interview",
  },
  {
    key: "decision",
    label: "Decision",
    stages: ["decision_pending", "offered", "hired", "offer_declined", "on_hold"],
    disabled: false,
    droppable: false,
    sub_labels: {
      decision_pending: "Pending approval",
      offered: "Offered",
      hired: "Hired",
      offer_declined: "Declined",
      on_hold: "On hold",
    },
    note: "Candidates move here when a decision is recorded",
  },
];

export const MOVES: Move[] = [
  { decision: "shortlist", from: "screened", to: "shortlisted", always_needs_reason: false },
  { decision: "reject", from: "screened", to: "rejected", always_needs_reason: false },
  { decision: "undo", from: "shortlisted", to: "screened", always_needs_reason: false },
  { decision: "undo_reject", from: "rejected", to: "screened", always_needs_reason: true },
];

export const ALL_STAGES = COLUMNS.flatMap((c) => c.stages);

export function card(id: number, overrides: Partial<Card> = {}): Card {
  return {
    application_id: id,
    label: `CV-${String(id).padStart(6, "0")}`,
    stage: "screened",
    tier: "possible_match",
    rank: id,
    fit_adjusted: 60 + id,
    coverage: 0.8,
    flags: [],
    suggested: false,
    consider_with_gaps: false,
    gaps: [],
    note_count: 0,
    assessment_status: "done",
    ...overrides,
  };
}

export function board(cards: Card[]): BoardData {
  return {
    job: { id: 3, title: "Lecturer", status: "open" },
    snapshot_id: 1,
    columns: COLUMNS,
    moves: MOVES,
    min_reason: 10,
    cards,
  };
}

export const CARDS: Card[] = [
  card(1, { tier: "strong_match", suggested: true, flags: ["ownership_check"], note_count: 2 }),
  card(2),
  card(3, { stage: "shortlisted", tier: "strong_match", suggested: true }),
  card(4, { stage: "rejected", tier: "unlikely_match", flags: ["must_have_gap"], gaps: ["Python"] }),
  card(5, { stage: "applied", tier: null, fit_adjusted: null, coverage: null, rank: null }),
];
