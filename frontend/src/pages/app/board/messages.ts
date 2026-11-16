// The words the board uses for a move that was made.

/** "CV-000004 moved from Shortlisted to Screened": the toast after a move, naming both lanes. */
export function movedMessage(code: string, from: string, to: string): string {
  return `${code} moved from ${from} to ${to}`;
}
