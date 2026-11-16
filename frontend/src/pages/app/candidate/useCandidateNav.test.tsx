import { act, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter, useLocation } from "react-router-dom";
import { describe, expect, it } from "vitest";
import type { Card } from "../board/types";
import { neighbours, rankingOrder, useCandidateNav } from "./useCandidateNav";

const card = (id: number, rank: number | null): Card => ({
  application_id: id,
  label: `CV-${id}`,
  stage: "screened",
  tier: null,
  rank,
  fit_adjusted: null,
  coverage: null,
  flags: [],
  suggested: false,
  consider_with_gaps: false,
  gaps: [],
  note_count: 0,
  assessment_status: null,
});

describe("rankingOrder", () => {
  it("sorts by rank, not by id, and leaves out the unranked", () => {
    expect(rankingOrder([card(1, 3), card(2, null), card(3, 1), card(4, 2)])).toEqual([3, 4, 1]);
  });
  it("is empty without cards", () => {
    expect(rankingOrder(undefined)).toEqual([]);
  });
});

describe("neighbours", () => {
  const order = [6, 7, 8];
  it("gives both neighbours in the middle", () => {
    expect(neighbours(order, 7)).toEqual({ previous: 6, next: 8, position: 2 });
  });
  it("has no previous at the first and no next at the last", () => {
    expect(neighbours(order, 6)).toEqual({ previous: null, next: 7, position: 1 });
    expect(neighbours(order, 8)).toEqual({ previous: 7, next: null, position: 3 });
  });
  it("has nothing for a candidate that is not ranked", () => {
    expect(neighbours(order, 99)).toEqual({ previous: null, next: null, position: null });
  });
});

function setup(applicationId: string, tab: string | null, cards = [card(6, 1), card(7, 2), card(8, 3), card(9, null)]) {
  let pathname = "";
  const wrapper = ({ children }: { children: ReactNode }) => (
    <MemoryRouter initialEntries={[`/app/candidates/${applicationId}`]}>
      <Where onChange={(p) => (pathname = p)} />
      {children}
    </MemoryRouter>
  );
  const hook = renderHook(() => useCandidateNav(cards, applicationId, tab), { wrapper });
  return { hook, path: () => pathname };
}

function Where({ onChange }: { onChange: (path: string) => void }) {
  const l = useLocation();
  onChange(l.pathname + l.search);
  return null;
}

describe("useCandidateNav", () => {
  it("goes to the next and the previous candidate", () => {
    const { hook, path } = setup("7", null);
    expect(hook.result.current.position).toBe(2);
    expect(hook.result.current.total).toBe(3);
    act(() => hook.result.current.go(1));
    expect(path()).toBe("/app/candidates/8");
  });

  it("goes back", () => {
    const { hook, path } = setup("7", null);
    act(() => hook.result.current.go(-1));
    expect(path()).toBe("/app/candidates/6");
  });

  it("stays put at the first and the last candidate", () => {
    const first = setup("6", null);
    act(() => first.hook.result.current.go(-1));
    expect(first.path()).toBe("/app/candidates/6");
    const last = setup("8", null);
    act(() => last.hook.result.current.go(1));
    expect(last.path()).toBe("/app/candidates/8");
  });

  it("does nothing for a candidate that is not ranked", () => {
    const { hook, path } = setup("9", null);
    expect(hook.result.current.position).toBeNull();
    act(() => hook.result.current.go(1));
    act(() => hook.result.current.go(-1));
    expect(path()).toBe("/app/candidates/9");
  });

  it("keeps the selected tab in the next address", () => {
    const { hook, path } = setup("7", "verification");
    act(() => hook.result.current.go(1));
    expect(path()).toBe("/app/candidates/8?tab=verification");
    expect(hook.result.current.hrefFor(6)).toBe("/app/candidates/6?tab=verification");
  });
});
