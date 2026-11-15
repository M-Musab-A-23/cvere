import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../../api.js";
import { useModelStatus } from "./useModelStatus";

const queue = (model: object) => ({ counts: {}, by_kind: {}, running: [], model });

describe("useModelStatus", () => {
  beforeEach(() => vi.restoreAllMocks());
  afterEach(() => vi.useRealTimers());

  it("gives the label and whether the model is busy", async () => {
    vi.spyOn(api, "queue").mockResolvedValue(queue({ busy: true, queued: 3, running: { id: 1 } }));
    const { result } = renderHook(() => useModelStatus());
    await vi.waitFor(() => expect(result.current).toEqual({ label: "Model busy: 3 jobs queued", busy: true }));
  });

  it("is null until the server has answered, and when it cannot be asked", async () => {
    const spy = vi.spyOn(api, "queue").mockRejectedValue(new Error("down"));
    const { result } = renderHook(() => useModelStatus());
    expect(result.current).toBeNull();
    await vi.waitFor(() => expect(spy).toHaveBeenCalled());
    expect(result.current).toBeNull();
  });

  it("refreshes on a timer and stops when it is unmounted", async () => {
    vi.useFakeTimers();
    const spy = vi
      .spyOn(api, "queue")
      .mockResolvedValueOnce(queue({ busy: true, queued: 3, running: {} }))
      .mockResolvedValue(queue({ busy: false, queued: 0, running: null }));
    const { result, unmount } = renderHook(() => useModelStatus());
    await act(async () => {
      await vi.advanceTimersByTimeAsync(0);
    });
    expect(result.current?.label).toBe("Model busy: 3 jobs queued");
    await act(async () => {
      await vi.advanceTimersByTimeAsync(5000);
    });
    expect(spy).toHaveBeenCalledTimes(2);
    expect(result.current).toEqual({ label: "Model idle", busy: false });
    unmount();
    await vi.advanceTimersByTimeAsync(10000);
    expect(spy).toHaveBeenCalledTimes(2);
  });
});
