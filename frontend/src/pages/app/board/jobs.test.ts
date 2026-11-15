import { describe, expect, it } from "vitest";
import { latestOpenJob, openJobs } from "./jobs";
import type { JobSummary } from "./types";

function job(id: number, status: JobSummary["status"], published: string | null, created = "2026-01-01T00:00:00"): JobSummary {
  return { id, title: `Job ${id}`, status, created_at: created, published_at: published };
}

describe("openJobs", () => {
  it("keeps only open jobs, newest published first", () => {
    const jobs = [
      job(1, "open", "2026-03-01T00:00:00"),
      job(2, "draft", null),
      job(3, "open", "2026-05-01T00:00:00"),
      job(4, "closed", "2026-06-01T00:00:00"),
    ];
    expect(openJobs(jobs).map((j) => j.id)).toEqual([3, 1]);
  });

  it("falls back to the creation time, and to the id on a tie", () => {
    const jobs = [job(5, "open", null, "2026-02-01T00:00:00"), job(6, "open", null, "2026-02-01T00:00:00")];
    expect(openJobs(jobs).map((j) => j.id)).toEqual([6, 5]);
  });

  it("does not change the list it is given", () => {
    const jobs = [job(1, "open", "2026-01-01T00:00:00"), job(2, "open", "2026-02-01T00:00:00")];
    openJobs(jobs);
    expect(jobs.map((j) => j.id)).toEqual([1, 2]);
  });
});

describe("latestOpenJob", () => {
  it("is the most recent open job", () => {
    expect(latestOpenJob([job(1, "open", "2026-03-01T00:00:00"), job(2, "open", "2026-04-01T00:00:00")])?.id).toBe(2);
  });

  it("is undefined when nothing is open", () => {
    expect(latestOpenJob([job(1, "draft", null), job(2, "closed", "2026-04-01T00:00:00")])).toBeUndefined();
    expect(latestOpenJob([])).toBeUndefined();
  });
});
