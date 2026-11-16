import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { afterEach, describe, expect, it } from "vitest";
import { Modal } from "./Modal";

function Page() {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" onClick={() => setOpen(true)}>
        Open
      </button>
      <Modal open={open} title="Check" onClose={() => setOpen(false)}>
        <button type="button">Inside</button>
      </Modal>
    </>
  );
}

afterEach(() => document.getElementById("root")?.remove());

describe("Modal", () => {
  it("makes the page behind it inert while open, and returns focus to the trigger after", async () => {
    const root = document.createElement("div");
    root.id = "root";
    document.body.appendChild(root);
    const user = userEvent.setup();
    render(<Page />, { container: root });
    const trigger = screen.getByRole("button", { name: "Open" });
    await user.click(trigger);
    expect(root).toHaveAttribute("inert");
    expect(screen.getByRole("dialog", { name: "Check" })).toBeInTheDocument();
    await user.keyboard("{Escape}");
    expect(root).not.toHaveAttribute("inert");
    expect(trigger).toHaveFocus();
  });
});
