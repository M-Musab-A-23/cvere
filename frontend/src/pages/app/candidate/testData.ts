// Responses shaped like the server's, for the candidate page tests.
import type { Move } from "../board/types";

export const MOVES: Move[] = [
  { decision: "shortlist", from: "screened", to: "shortlisted", always_needs_reason: false },
  { decision: "reject", from: "screened", to: "rejected", always_needs_reason: false },
  { decision: "undo", from: "shortlisted", to: "screened", always_needs_reason: false },
  { decision: "undo_reject", from: "rejected", to: "screened", always_needs_reason: true },
];
