import { act, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../api.js";
import QueueIndicator, { queueLabel, queueSummary } from "./QueueIndicator.jsx";

const queue = (model) => ({ counts: {}, by_kind: {}, running: [], model });

describe("queueSummary", () => {
  it("says the model is busy and how many jobs wait", () => {
    expect(queueSummary(queue({ busy: true, queued: 3, running: {} }))).toBe("Model busy: 3 jobs queued");
    expect(queueSummary(queue({ busy: true, queued: 1, running: {} }))).toBe("Model busy: 1 job queued");
    expect(queueSummary(queue({ busy: true, queued: 0, running: {} }))).toBe("Model busy: no jobs waiting");
  });

  it("says when the model is idle", () => {
    expect(queueSummary(queue({ busy: false, queued: 0, running: null }))).toBe("Model idle");
    expect(queueSummary(queue({ busy: false, queued: 2, running: null }))).toBe("Model idle: 2 jobs queued");
  });

  it("says nothing without an answer", () => {
    expect(queueSummary(null)).toBeNull();
  });
});

describe("queueLabel", () => {
  it("gives the position of a queued job and 'Running' for a running one", () => {
    expect(queueLabel({ job_status: "queued", job_kind: "parse", queue_position: 4 })).toBe("Queued, position 4");
    expect(queueLabel({ job_status: "running", job_kind: "parse", queue_position: null })).toBe("Running");
  });

  it("ignores a job of another kind and items with no job", () => {
    expect(queueLabel({ job_status: "queued", job_kind: "assess", queue_position: 2 }, "parse")).toBeNull();
    expect(queueLabel({ job_status: null })).toBeNull();
    expect(queueLabel(null)).toBeNull();
  });
});

describe("QueueIndicator", () => {
  beforeEach(() => vi.restoreAllMocks());
  afterEach(() => vi.useRealTimers());

  it("shows the queue in the header", async () => {
    vi.spyOn(api, "queue").mockResolvedValue(queue({ busy: true, queued: 3, running: { id: 1 } }));
    render(<QueueIndicator />);
    expect(await screen.findByRole("status")).toHaveTextContent("Model busy: 3 jobs queued");
  });

  it("shows nothing when the server cannot be asked", async () => {
    const spy = vi.spyOn(api, "queue").mockRejectedValue(new Error("down"));
    render(<QueueIndicator />);
    await vi.waitFor(() => expect(spy).toHaveBeenCalled());
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });

  it("refreshes on a timer", async () => {
    vi.useFakeTimers();
    const spy = vi
      .spyOn(api, "queue")
      .mockResolvedValueOnce(queue({ busy: true, queued: 3, running: {} }))
      .mockResolvedValue(queue({ busy: false, queued: 0, running: null }));
    render(<QueueIndicator />);
    await act(async () => {
      await vi.advanceTimersByTimeAsync(0);
    });
    expect(screen.getByRole("status")).toHaveTextContent("Model busy: 3 jobs queued");
    await act(async () => {
      await vi.advanceTimersByTimeAsync(5000);
    });
    expect(spy).toHaveBeenCalledTimes(2);
    expect(screen.getByRole("status")).toHaveTextContent("Model idle");
  });
});
