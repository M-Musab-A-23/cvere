import { act, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../../../api.js";
import { ToastProvider } from "../../../components/ui/Toast";
import { CARDS, board } from "./testData";
import type { BoardData } from "./types";
import { useBoardMoves } from "./useBoardMoves";

const wrapper = ({ children }: { children: ReactNode }) => <ToastProvider>{children}</ToastProvider>;
const stageOf = (cards: BoardData["cards"], id: number) => cards.find((c) => c.application_id === id)?.stage;

afterEach(() => vi.restoreAllMocks());

describe("useBoardMoves", () => {
  it("shows a move at once, keeps it while the data is the same, and lets new data replace it", () => {
    vi.spyOn(api, "decide").mockReturnValue(new Promise(() => undefined));
    const first = board(CARDS);
    const { result, rerender } = renderHook(({ data }) => useBoardMoves(data), { wrapper, initialProps: { data: first } });
    const card = first.cards.find((c) => c.application_id === 1)!;
    expect(card.stage).toBe("screened");

    act(() => result.current.request(card, "shortlisted"));
    expect(stageOf(result.current.cards, 1)).toBe("shortlisted");

    rerender({ data: first });
    expect(stageOf(result.current.cards, 1)).toBe("shortlisted");

    // The server's own data is the truth once it arrives, in the same render that brings it.
    rerender({ data: board(CARDS) });
    expect(stageOf(result.current.cards, 1)).toBe("screened");
  });
});
