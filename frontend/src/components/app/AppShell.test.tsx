import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AppShell } from "./AppShell";

/** Makes matchMedia answer for a window of this width, for the max-width queries the shell uses. */
function viewport(width: number) {
  vi.stubGlobal(
    "matchMedia",
    (query: string) => {
      const max = /max-width:\s*(\d+)px/.exec(query);
      return {
        matches: max ? width <= Number(max[1]) : false,
        media: query,
        addEventListener: () => undefined,
        removeEventListener: () => undefined,
      };
    }
  );
}

function renderShell(path = "/app") {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route
          path="*"
          element={
            <AppShell user={{ name: "Sara Khan", role: "recruiter" }} model={null} onSignOut={() => undefined}>
              <h1>Page</h1>
            </AppShell>
          }
        />
      </Routes>
    </MemoryRouter>
  );
}

afterEach(() => vi.unstubAllGlobals());

describe("AppShell", () => {
  it("shows the sidebar, the top bar and the page in the main panel", () => {
    viewport(1440);
    renderShell();
    expect(screen.getByRole("navigation", { name: "Workspace" })).toBeInTheDocument();
    expect(screen.getByRole("banner")).toBeInTheDocument();
    const main = screen.getByRole("main");
    expect(within(main).getByRole("heading", { name: "Page" })).toBeInTheDocument();
    expect(main.className).toContain("overflow-y-auto");
  });

  it("has a skip link to the main panel", () => {
    viewport(1440);
    renderShell();
    expect(screen.getByRole("link", { name: "Skip to content" })).toHaveAttribute("href", "#main");
  });

  it("lets a keyboard user focus and scroll the main panel, by name", async () => {
    viewport(1440);
    renderShell();
    const main = screen.getByRole("main", { name: "Main content" });
    expect(main).toHaveAttribute("id", "main");
    expect(main).toHaveAttribute("tabindex", "0");
    expect(main.className).toContain("focus-ring");
    expect(main.className).not.toContain("outline-none");
    // The scrollbar's space is always kept, so the page does not shift when it appears.
    expect(main.className).toContain("[scrollbar-gutter:stable]");
    // Tab from the skip link and the sidebar reaches the panel even when the page in it has
    // nothing focusable, as an empty list does.
    const user = userEvent.setup();
    for (let i = 0; i < 40 && document.activeElement !== main; i++) await user.tab();
    expect(main).toHaveFocus();
  });

  it("puts every page on the design system panel", () => {
    viewport(1440);
    renderShell();
    expect(screen.getByRole("main").className).toContain("ds");
    expect(document.querySelector(".app-legacy")).toBeNull();
  });

  it("keeps the full sidebar and no menu button above 1024px", () => {
    viewport(1280);
    renderShell();
    expect(screen.getByText("Recruiter workspace")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Open menu" })).not.toBeInTheDocument();
  });

  it("collapses the sidebar to icons at 1024px", () => {
    viewport(1024);
    renderShell();
    expect(screen.queryByText("Recruiter workspace")).not.toBeInTheDocument();
    expect(within(screen.getByRole("navigation", { name: "Workspace" })).getByRole("link", { name: "Jobs" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Open menu" })).not.toBeInTheDocument();
  });

  it("replaces the sidebar with a drawer at 768px", async () => {
    viewport(768);
    renderShell();
    expect(screen.queryByRole("navigation", { name: "Workspace" })).not.toBeInTheDocument();
    const user = userEvent.setup();
    const button = screen.getByRole("button", { name: "Open menu" });
    await user.click(button);
    const dialog = await screen.findByRole("dialog", { name: "Menu" });
    expect(button).toHaveAttribute("aria-expanded", "true");
    expect(within(dialog).getByRole("navigation", { name: "Workspace" })).toBeInTheDocument();
    await user.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(button).toHaveFocus();
    expect(button).toHaveAttribute("aria-expanded", "false");
  });

  it("closes the drawer when a link in it is followed", async () => {
    viewport(390);
    renderShell();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Open menu" }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("link", { name: "Jobs" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });
});
