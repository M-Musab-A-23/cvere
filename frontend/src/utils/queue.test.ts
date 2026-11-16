import { describe, expect, it } from "vitest";
import { queueLabel, queueSummary } from "./queue";

const queue = (model: { busy: boolean; queued: number; running: unknown }) => ({ counts: {}, by_kind: {}, running: [], model });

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
