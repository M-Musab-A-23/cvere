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

  it("shows no search box until search exists, and no placeholder promising one", () => {
    const { container } = render(<AppTopBar user={user} model={null} />);
    expect(screen.queryByRole("searchbox")).not.toBeInTheDocument();
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
    expect(container).not.toHaveTextContent(/arrives later/i);
    expect(container.querySelector("[placeholder]")).toBeNull();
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
