import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { AppTopBar } from "./AppTopBar";

const user = { name: "Sara Khan", role: "recruiter" };

describe("AppTopBar", () => {
  it("shows the user's name and role", () => {
    render(<AppTopBar user={user} model={null} />);
    expect(screen.getByText("Sara Khan")).toBeInTheDocument();
    expect(screen.getByText("recruiter")).toBeInTheDocument();
  });

  it("has a disabled search that says it arrives later, and never lists results", () => {
    render(<AppTopBar user={user} model={null} />);
    const search = screen.getByRole("searchbox", { name: /Search/ });
    expect(search).toBeDisabled();
    expect(search.closest("[title]")).toHaveAttribute("title", "Search arrives later");
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
  });

  it("shows the model state when the server gave one, and leaves the pill out otherwise", () => {
    const { rerender } = render(<AppTopBar user={user} model={{ label: "Model busy: 3 jobs queued", busy: true }} />);
    expect(screen.getByRole("status")).toHaveTextContent("Model busy: 3 jobs queued");
    rerender(<AppTopBar user={user} model={null} />);
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });

  it("has no menu button unless a handler is given, and calls it when pressed", async () => {
    const onOpenMenu = vi.fn();
    const { rerender } = render(<AppTopBar user={user} model={null} />);
    expect(screen.queryByRole("button", { name: "Open menu" })).not.toBeInTheDocument();
    rerender(<AppTopBar user={user} model={null} onOpenMenu={onOpenMenu} menuControls="drawer" />);
    const button = screen.getByRole("button", { name: "Open menu" });
    expect(button).toHaveAttribute("aria-expanded", "false");
    expect(button).toHaveAttribute("aria-controls", "drawer");
    await userEvent.setup().click(button);
    expect(onOpenMenu).toHaveBeenCalledOnce();
  });
});
