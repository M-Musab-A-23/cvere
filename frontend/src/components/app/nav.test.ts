import { describe, expect, it } from "vitest";
import { isBoardPath, isRestyledPath, navFor } from "./nav";

const labels = (role: string) => navFor(role).flatMap((s) => s.items.map((i) => i.label));

describe("navFor", () => {
  it("shows an admin every page that exists", () => {
    expect(labels("admin")).toEqual([
      "Dashboard",
      "Jobs",
      "Activity",
      "Pipeline board",
      "Interviews",
      "Review requests",
      "Approvals",
      "Fairness",
      "Users",
      "Data retention",
    ]);
  });

  it("shows a recruiter the staff pages but not the admin ones", () => {
    expect(labels("recruiter")).toEqual(["Dashboard", "Jobs", "Activity", "Pipeline board", "Interviews", "Review requests"]);
  });

  it("shows an interviewer only the jobs and their interviews", () => {
    expect(labels("interviewer")).toEqual(["Jobs", "Interviews"]);
  });

  it("shows nothing to an unknown role, and leaves out sections that are empty", () => {
    expect(navFor("visitor")).toEqual([]);
    expect(navFor("interviewer").map((s) => s.title)).toEqual(["Workspace", "Hiring"]);
  });

  it("does not list pages that do not exist yet", () => {
    expect(labels("admin")).not.toContain("Evaluation");
  });

  it("lists the pipeline board under Hiring for staff only", () => {
    const hiring = navFor("recruiter").find((s) => s.title === "Hiring");
    expect(hiring?.items[0]).toMatchObject({ label: "Pipeline board", to: "/app/pipeline" });
    expect(labels("interviewer")).not.toContain("Pipeline board");
  });

  it("makes Pipeline board current on every job board and on /app/pipeline, and Jobs not", () => {
    const items = navFor("admin").flatMap((s) => s.items);
    const pipeline = items.find((i) => i.id === "pipeline")!;
    const jobs = items.find((i) => i.id === "jobs")!;
    for (const path of ["/app/pipeline", "/app/jobs/7/board", "/app/jobs/12/board/"]) {
      expect(pipeline.active?.(path)).toBe(true);
      expect(jobs.active?.(path)).toBe(false);
    }
    for (const path of ["/app/jobs", "/app/jobs/7", "/app/jobs/new"]) {
      expect(pipeline.active?.(path)).toBe(false);
      expect(jobs.active?.(path)).toBe(true);
    }
  });

  it("attaches a count only where one is given", () => {
    const items = navFor("admin", { jobs: 3, approvals: 1 }).flatMap((s) => s.items);
    expect(items.find((i) => i.id === "jobs")?.count).toBe(3);
    expect(items.find((i) => i.id === "approvals")?.count).toBe(1);
    expect(items.find((i) => i.id === "activity")?.count).toBeUndefined();
  });

  it("points every item at a route under /app", () => {
    for (const item of navFor("admin").flatMap((s) => s.items)) expect(item.to).toMatch(/^\/app(\/|$)/);
  });
});

describe("isBoardPath", () => {
  it("matches the board of one job only", () => {
    expect(isBoardPath("/app/jobs/7/board")).toBe(true);
    expect(isBoardPath("/app/jobs/7")).toBe(false);
    expect(isBoardPath("/app/jobs/7/board/extra")).toBe(false);
    expect(isBoardPath("/app/jobs/board")).toBe(false);
  });
});

describe("isRestyledPath", () => {
  it("is true for the dashboard, the pipeline and a job board, with or without a trailing slash", () => {
    for (const path of ["/app", "/app/", "/app/pipeline", "/app/jobs/7/board", "/app/jobs/7/board/", "/app/candidates/3", "/app/jobs", "/app/jobs/new", "/app/jobs/7", "/app/interviews", "/app/interviews/30", "/app/approvals", "/app/reviews", "/app/fairness", "/app/users", "/app/retention", "/app/activity"]) {
      expect(isRestyledPath(path), path).toBe(true);
    }
  });

  it("is false for the pages not restyled yet", () => {
    for (const path of ["/app/candidates", "/app/unknown"]) {
      expect(isRestyledPath(path), path).toBe(false);
    }
  });
});
