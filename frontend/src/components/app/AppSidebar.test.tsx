import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { AppSidebar } from "./AppSidebar";

function renderSidebar(role: string, path = "/app", props: Partial<React.ComponentProps<typeof AppSidebar>> = {}) {
  render(
    <MemoryRouter initialEntries={[path]}>
      <AppSidebar user={{ name: "Sara Khan", role }} onSignOut={() => undefined} {...props} />
    </MemoryRouter>
  );
  return within(screen.getByRole("navigation", { name: "Workspace" }));
}

const names = (nav: ReturnType<typeof renderSidebar>) => nav.getAllByRole("link").map((a) => a.textContent);

describe("AppSidebar", () => {
  it("lists every section for an admin", () => {
    const nav = renderSidebar("admin");
    expect(nav.getAllByRole("group").map((g) => g.getAttribute("aria-label"))).toEqual([
      "Workspace",
      "Hiring",
      "Insight",
      "Admin",
    ]);
    expect(names(nav)).toContain("Data retention");
    expect(nav.getByRole("link", { name: "Fairness" })).toHaveAttribute("href", "/app/fairness");
  });

  it("hides the admin pages from a recruiter", () => {
    const nav = renderSidebar("recruiter");
    expect(nav.getByRole("link", { name: "Dashboard" })).toBeInTheDocument();
    for (const hidden of ["Approvals", "Fairness", "Users", "Data retention"]) {
      expect(nav.queryByRole("link", { name: hidden })).not.toBeInTheDocument();
    }
    expect(nav.queryAllByRole("group").map((g) => g.getAttribute("aria-label"))).toEqual(["Workspace", "Hiring"]);
  });

  it("shows an interviewer only the jobs and the interviews, and no dashboard", () => {
    const nav = renderSidebar("interviewer", "/app/jobs");
    expect(names(nav)).toEqual(["Jobs", "Interviews"]);
  });

  it("marks the page being viewed", () => {
    const nav = renderSidebar("admin", "/app/fairness");
    expect(nav.getByRole("link", { name: "Fairness" })).toHaveAttribute("aria-current", "page");
    expect(nav.getByRole("link", { name: "Dashboard" })).not.toHaveAttribute("aria-current");
  });

  it("shows counts only for the items that have one", () => {
    const nav = renderSidebar("admin", "/app", { counts: { jobs: 3, approvals: 1 } });
    expect(nav.getByRole("link", { name: /^Jobs[ ,]+3$/ })).toBeInTheDocument();
    expect(nav.getByRole("link", { name: /^Approvals[ ,]+1$/ })).toBeInTheDocument();
    expect(nav.getByRole("link", { name: "Activity" })).toBeInTheDocument();
  });

  it("shows the user card with sign out", () => {
    renderSidebar("recruiter");
    expect(screen.getByText("Sara Khan")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Sign out" })).toBeInTheDocument();
  });

  it("is icon only when collapsed", () => {
    const nav = renderSidebar("admin", "/app", { collapsed: true });
    expect(nav.getByRole("link", { name: "Jobs" })).toBeInTheDocument();
    expect(screen.queryByText("Recruiter workspace")).not.toBeInTheDocument();
  });

  it("spaces its groups and items with the spacing tokens and keeps the user card at the bottom", () => {
    const nav = renderSidebar("admin");
    const aside = nav.container.querySelector("aside")!;
    expect(aside).toHaveClass("py-ds-sm", "gap-[calc(var(--spacing-xs)/2)]");
    expect(nav.getByRole("navigation", { name: "Workspace" })).toHaveClass("mt-ds-xs");
    expect(aside.lastElementChild).toHaveClass("mt-auto");
    expect(aside.lastElementChild).toHaveTextContent("Sara Khan");
  });

  it("scrolls only when it has to, with a thin scrollbar in the panel colours", () => {
    const aside = renderSidebar("admin").container.querySelector("aside")!;
    expect(aside).toHaveClass("overflow-y-auto", "[scrollbar-width:thin]", "[scrollbar-color:var(--color-border-strong)_transparent]");
  });
});
