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

  it("puts a page that is not restyled yet on the light surface", () => {
    viewport(1440);
    const { container } = render(
      <MemoryRouter>
        <AppShell user={{ name: "Sara Khan", role: "admin" }} model={null} onSignOut={() => undefined} legacy>
          <p>Old page</p>
        </AppShell>
      </MemoryRouter>
    );
    expect(container.querySelector(".app-legacy")).toContainElement(screen.getByText("Old page"));
    expect(screen.getByRole("main").className).not.toContain("ds");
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
