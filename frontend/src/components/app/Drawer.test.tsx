import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { Drawer } from "./Drawer";

function Harness() {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button onClick={() => setOpen(true)}>Open menu</button>
      <a href="#behind">Behind the drawer</a>
      <Drawer open={open} onClose={() => setOpen(false)} id="menu" label="Menu">
        <a href="#one">First</a>
        <button>Last</button>
      </Drawer>
    </>
  );
}

describe("Drawer", () => {
  it("is not in the page until it is opened", () => {
    render(<Harness />);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("opens as a modal dialog and puts focus inside it", async () => {
    render(<Harness />);
    await userEvent.setup().click(screen.getByRole("button", { name: "Open menu" }));
    const dialog = await screen.findByRole("dialog", { name: "Menu" });
    expect(dialog).toHaveAttribute("aria-modal", "true");
    expect(dialog).toHaveAttribute("id", "menu");
    expect(screen.getByRole("link", { name: "First" })).toHaveFocus();
  });

  it("closes on Escape and returns focus to the button that opened it", async () => {
    render(<Harness />);
    const user = userEvent.setup();
    const opener = screen.getByRole("button", { name: "Open menu" });
    await user.click(opener);
    await screen.findByRole("dialog");
    await user.keyboard("{Escape}");
    await expectClosed();
    expect(opener).toHaveFocus();
  });

  it("keeps Tab inside the drawer", async () => {
    render(<Harness />);
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Open menu" }));
    await screen.findByRole("dialog");
    await user.tab();
    expect(screen.getByRole("button", { name: "Last" })).toHaveFocus();
    await user.tab();
    expect(screen.getByRole("link", { name: "First" })).toHaveFocus();
    await user.tab({ shift: true });
    expect(screen.getByRole("button", { name: "Last" })).toHaveFocus();
    expect(screen.getByRole("link", { name: "Behind the drawer" })).not.toHaveFocus();
  });

  it("closes on a click on the backdrop", async () => {
    const { container } = render(<Harness />);
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Open menu" }));
    await screen.findByRole("dialog");
    await user.click(container.ownerDocument.querySelector('[aria-hidden="true"].absolute.inset-0') as Element);
    await expectClosed();
  });
});

const expectClosed = () => waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
