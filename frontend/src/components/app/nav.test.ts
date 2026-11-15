import { describe, expect, it } from "vitest";
import { navFor } from "./nav";

const labels = (role: string) => navFor(role).flatMap((s) => s.items.map((i) => i.label));

describe("navFor", () => {
  it("shows an admin every page that exists", () => {
    expect(labels("admin")).toEqual([
      "Dashboard",
      "Jobs",
      "Activity",
      "Interviews",
      "Review requests",
      "Approvals",
      "Fairness",
      "Users",
      "Data retention",
    ]);
  });

  it("shows a recruiter the staff pages but not the admin ones", () => {
    expect(labels("recruiter")).toEqual(["Dashboard", "Jobs", "Activity", "Interviews", "Review requests"]);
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
    expect(labels("admin")).not.toContain("Pipeline board");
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
