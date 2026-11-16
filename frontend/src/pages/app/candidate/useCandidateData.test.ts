import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../../../api.js";
import { MOVES } from "./testData";
import { useCandidateData } from "./useCandidateData";

const assessment = { status: "done", flags: [], notes: [], dimensions: [], evidence: [], started_at: null };

beforeEach(() => {
  vi.spyOn(api, "application").mockResolvedValue({ id: 7, job_id: 1, parse_status: "parsed", stage: "screened" });
  vi.spyOn(api, "assessment").mockResolvedValue(assessment);
  vi.spyOn(api, "job").mockResolvedValue({ id: 1, title: "Backend Engineer" });
  vi.spyOn(api, "board").mockResolvedValue({
    job: { id: 1 },
    moves: MOVES,
    cards: [
      { application_id: 7, stage: "screened", rank: 1, suggested: true },
      { application_id: 8, stage: "shortlisted", rank: 2, suggested: false },
    ],
  });
  vi.spyOn(api, "ranking").mockResolvedValue({
    candidates: [{ application_id: 7, rank: 1, tier: "strong_match" }],
  });
});
afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

describe("useCandidateData", () => {
  it("gives staff the job, the board card, the ranking item and the moves for the stage", async () => {
    const { result } = renderHook(() => useCandidateData("7", true));
    await waitFor(() => expect(result.current.card).toBeDefined());
    await waitFor(() => expect(result.current.rankItem).toBeDefined());
    expect(result.current.job?.title).toBe("Backend Engineer");
    expect(result.current.label).toBe("CV-000007");
    expect(result.current.stage).toBe("screened");
    expect(result.current.available.map((m) => m.decision)).toEqual(["shortlist", "reject"]);
    expect(result.current.parsed).toBe(true);
  });

  it("does not ask an interviewer for the board or the ranking", async () => {
    const { result } = renderHook(() => useCandidateData("7", false));
    await waitFor(() => expect(result.current.job).not.toBeNull());
    expect(api.board).not.toHaveBeenCalled();
    expect(api.ranking).not.toHaveBeenCalled();
    expect(result.current.available).toEqual([]);
  });

  it("falls back to the application's own stage without a board", async () => {
    const { result } = renderHook(() => useCandidateData("7", false));
    await waitFor(() => expect(result.current.app).toBeTruthy());
    expect(result.current.stage).toBe("screened");
  });

  it("reads the board and the ranking again after a bump", async () => {
    const { result } = renderHook(() => useCandidateData("7", true));
    await waitFor(() => expect(result.current.card).toBeDefined());
    act(() => result.current.bump());
    await waitFor(() => expect(api.board).toHaveBeenCalledTimes(2));
    expect(api.ranking).toHaveBeenCalledTimes(2);
  });

  it("polls while the assessment runs and counts the elapsed time", async () => {
    vi.mocked(api.assessment).mockResolvedValue({
      ...assessment,
      status: "running",
      started_at: new Date(Date.now() - 65000).toISOString().replace("Z", ""),
    });
    const { result } = renderHook(() => useCandidateData("7", true));
    await waitFor(() => expect(result.current.running).toBe(true));
    expect(result.current.elapsed).toBeGreaterThanOrEqual(64);
    const calls = vi.mocked(api.assessment).mock.calls.length;
    await waitFor(() => expect(vi.mocked(api.assessment).mock.calls.length).toBeGreaterThan(calls), { timeout: 5000 });
  });

  it("does not poll once the assessment is done", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const { result } = renderHook(() => useCandidateData("7", true));
    await waitFor(() => expect(result.current.result?.status).toBe("done"));
    await act(() => vi.advanceTimersByTimeAsync(7000));
    expect(api.assessment).toHaveBeenCalledTimes(1);
    expect(result.current.running).toBe(false);
  });
});
