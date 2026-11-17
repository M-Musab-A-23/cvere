// Rubric weights are fractions on the server (they add up to 1) and percentages on the screen.

/** "27%" for a weight of 0.267. */
export function formatWeight(fraction: number): string {
  return `${Math.round(fraction * 100)}%`;
}

/** A weight as the number typed in a percentage field: 0.2667 becomes "26.67". */
export function toPercentInput(fraction: number): string {
  return String(Math.round(fraction * 10_000) / 100);
}

/** The fraction the server expects from a percentage typed in a field; anything unreadable is 0. */
export function fromPercentInput(text: string): number {
  return (Number.parseFloat(text) || 0) / 100;
}

/** "100%" or "87.5%" for a sum of percentages, to one decimal place at most. */
export function formatPercentTotal(percent: number): string {
  return `${Math.round(percent * 10) / 10}%`;
}
