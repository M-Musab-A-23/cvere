export const PAGE_SIZE = 50;

export type Filters = { actor_id: string; action: string; job_id: string; date_from: string; date_to: string };
export const NO_FILTERS: Filters = { actor_id: "", action: "", job_id: "", date_from: "", date_to: "" };

export type ActivityRow = {
  id: number;
  at: string;
  actor: string;
  action: string;
  text: string;
  entity_type: string;
  entity_id: number | null;
  job_id: number | null;
  job_title: string | null;
};

export type ActivityPage = { items: ActivityRow[]; total: number; page: number; page_size: number; pages: number };

/** Words for the action filter: the raw action, made readable. */
export function actionLabel(action: string): string {
  const text = action.replace(/_/g, " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/** A start date after the end date cannot be applied. */
export function rangeProblem(filters: Pick<Filters, "date_from" | "date_to">): string | null {
  return filters.date_from && filters.date_to && filters.date_from > filters.date_to ? "The start date is after the end date." : null;
}

export function filtersActive(filters: Filters): boolean {
  return Object.values(filters).some(Boolean);
}
