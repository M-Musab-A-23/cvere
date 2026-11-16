import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation, useNavigationType } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { LegacyRedirect, appPath } from "./LegacyRedirect";

function Where() {
  const location = useLocation();
  const type = useNavigationType();
  return (
    <p data-testid="where">
      {`${location.pathname}${location.search}${location.hash} ${type} ${JSON.stringify(location.state)}`}
    </p>
  );
}

function renderAt(entry: string | { pathname: string; search?: string; state?: unknown }) {
  return render(
    <MemoryRouter initialEntries={["/before", entry]} initialIndex={1}>
      <Routes>
        <Route path="/recruiter/*" element={<LegacyRedirect />} />
        <Route path="/recruiter" element={<LegacyRedirect />} />
        <Route path="/app/applications/*" element={<LegacyRedirect />} />
        <Route path="*" element={<Where />} />
      </Routes>
    </MemoryRouter>
  );
}

describe("appPath", () => {
  it("swaps the old base for /app and leaves other paths alone", () => {
    expect(appPath("/recruiter")).toBe("/app");
    expect(appPath("/recruiter/jobs/7/board")).toBe("/app/jobs/7/board");
    expect(appPath("/recruiter/applications/9")).toBe("/app/candidates/9");
    expect(appPath("/app/applications/9")).toBe("/app/candidates/9");
    expect(appPath("/recruiters")).toBe("/recruiters");
    expect(appPath("/careers/recruiter")).toBe("/careers/recruiter");
  });
});

describe("old /recruiter URLs", () => {
  it.each([
    ["/recruiter", "/app"],
    ["/recruiter/jobs", "/app/jobs"],
    ["/recruiter/jobs/new", "/app/jobs/new"],
    ["/recruiter/jobs/7", "/app/jobs/7"],
    ["/recruiter/jobs/7/board", "/app/jobs/7/board"],
    ["/recruiter/applications/12", "/app/candidates/12"],
    ["/app/applications/12", "/app/candidates/12"],
    ["/recruiter/interviews", "/app/interviews"],
    ["/recruiter/interviews/5", "/app/interviews/5"],
    ["/recruiter/activity", "/app/activity"],
    ["/recruiter/reviews", "/app/reviews"],
    ["/recruiter/approvals", "/app/approvals"],
    ["/recruiter/users", "/app/users"],
    ["/recruiter/fairness", "/app/fairness"],
    ["/recruiter/retention", "/app/retention"],
  ])("%s is replaced with %s", async (from, to) => {
    renderAt(from);
    expect(await screen.findByTestId("where")).toHaveTextContent(new RegExp(`^${to} REPLACE`));
  });

  it("keeps the query string and hash", async () => {
    renderAt("/recruiter/applications/12?tab=decision#notes");
    expect(await screen.findByTestId("where")).toHaveTextContent("/app/candidates/12?tab=decision#notes REPLACE");
  });

  it("keeps ?tab= when the app path is the old one", async () => {
    renderAt("/app/applications/12?tab=verification");
    expect(await screen.findByTestId("where")).toHaveTextContent("/app/candidates/12?tab=verification REPLACE");
  });

  it("keeps the history state", async () => {
    renderAt({ pathname: "/recruiter/fairness", search: "?job=9", state: { from: "dashboard" } });
    expect(await screen.findByTestId("where")).toHaveTextContent('/app/fairness?job=9 REPLACE {"from":"dashboard"}');
  });
});
