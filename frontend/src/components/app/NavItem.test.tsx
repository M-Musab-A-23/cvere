import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { NavGroup, NavItem } from "./NavItem";

function renderAt(path: string, collapsed = false) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <nav aria-label="Test">
        <NavGroup>
          <NavItem to="/app" label="Dashboard" icon="dashboard" end collapsed={collapsed} />
          <NavItem to="/app/jobs" label="Jobs" icon="briefcase" count={3} collapsed={collapsed} />
          <NavItem to="/app/activity" label="Activity" icon="activity" collapsed={collapsed} />
        </NavGroup>
      </nav>
    </MemoryRouter>
  );
}

describe("NavItem", () => {
  it("marks only the link for the current route with aria-current", () => {
    renderAt("/app/jobs");
    expect(screen.getByRole("link", { name: /Jobs/ })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Dashboard" })).not.toHaveAttribute("aria-current");
    expect(screen.getByRole("link", { name: "Activity" })).not.toHaveAttribute("aria-current");
  });

  it("keeps a parent active for the pages below it, except where end is set", () => {
    renderAt("/app/jobs/7/board");
    expect(screen.getByRole("link", { name: /Jobs/ })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Dashboard" })).not.toHaveAttribute("aria-current");
  });

  it("lets an active rule decide, so a page below another item's path can have its own item", () => {
    const isBoard = (path: string) => /\/board$/.test(path);
    render(
      <MemoryRouter initialEntries={["/app/jobs/7/board"]}>
        <NavGroup>
          <NavItem to="/app/jobs" label="Jobs" icon="briefcase" active={(path) => !isBoard(path)} />
          <NavItem to="/app/pipeline" label="Pipeline board" icon="board" active={isBoard} />
        </NavGroup>
      </MemoryRouter>
    );
    expect(screen.getByRole("link", { name: "Pipeline board" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Jobs" })).not.toHaveAttribute("aria-current");
  });

  it("follows the route when a link is followed", async () => {
    renderAt("/app");
    expect(screen.getByRole("link", { name: "Dashboard" })).toHaveAttribute("aria-current", "page");
    await userEvent.setup().click(screen.getByRole("link", { name: "Activity" }));
    expect(screen.getByRole("link", { name: "Activity" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Dashboard" })).not.toHaveAttribute("aria-current");
  });

  it("draws the sky pill behind the active item only", () => {
    const { container } = renderAt("/app/activity");
    const pills = container.querySelectorAll("span.bg-nav-active");
    expect(pills).toHaveLength(1);
    expect(screen.getByRole("link", { name: "Activity" }).contains(pills[0])).toBe(true);
  });

  it("shows a count when there is one", () => {
    renderAt("/app");
    expect(screen.getByRole("link", { name: /^Jobs[ ,]+3$/ })).toBeInTheDocument();
  });

  it("can be reached with the keyboard in order", async () => {
    renderAt("/app");
    const user = userEvent.setup();
    await user.tab();
    expect(screen.getByRole("link", { name: "Dashboard" })).toHaveFocus();
    await user.tab();
    expect(screen.getByRole("link", { name: /Jobs/ })).toHaveFocus();
    expect(screen.getByRole("link", { name: /Jobs/ }).className).toContain("focus-ring");
  });

  it("shows only the icon when collapsed, and keeps the name and count for assistive technology", () => {
    renderAt("/app/jobs", true);
    const link = screen.getByRole("link", { name: "Jobs, 3" });
    expect(link).toHaveAttribute("aria-current", "page");
    expect(link.querySelector("span.truncate")).toBeNull();
    expect(link.querySelector('[aria-hidden="true"].absolute.left-full')).toHaveTextContent("Jobs, 3");
  });
});
