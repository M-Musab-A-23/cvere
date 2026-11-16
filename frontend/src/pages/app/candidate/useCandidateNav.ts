import { useCallback, useMemo } from "react";
import { useNavigate } from "react-router-dom";
import type { Card } from "../board/types";

/** The application ids of the ranked candidates, best first. A candidate without a rank is not
 *  in the list, so J and K never land on someone the ranking has not placed. */
export function rankingOrder(cards: readonly Card[] | undefined): number[] {
  return (cards ?? [])
    .filter((c) => c.rank != null)
    .sort((a, b) => (a.rank as number) - (b.rank as number))
    .map((c) => c.application_id);
}

/** The ids before and after `current` in `order`, or null at either end and when `current` is not in it. */
export function neighbours(order: readonly number[], current: number): { previous: number | null; next: number | null; position: number | null } {
  const at = order.indexOf(current);
  if (at < 0) return { previous: null, next: null, position: null };
  return { previous: order[at - 1] ?? null, next: order[at + 1] ?? null, position: at + 1 };
}

/** J and K and the previous and next buttons: moves through the job's ranking, keeping the tab. */
export function useCandidateNav(cards: readonly Card[] | undefined, applicationId: string, tab: string | null) {
  const navigate = useNavigate();
  const order = useMemo(() => rankingOrder(cards), [cards]);
  const { previous, next, position } = useMemo(() => neighbours(order, Number(applicationId)), [order, applicationId]);

  const hrefFor = useCallback((id: number) => `/app/candidates/${id}${tab ? `?tab=${tab}` : ""}`, [tab]);
  const go = useCallback(
    (step: 1 | -1) => {
      const target = step === 1 ? next : previous;
      if (target != null) navigate(hrefFor(target));
    },
    [next, previous, navigate, hrefFor]
  );

  return { order, position, total: order.length, previous, next, go, hrefFor };
}
