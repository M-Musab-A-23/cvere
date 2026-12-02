import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { Disclosure } from "./Disclosure";

describe("Disclosure", () => {
  it("is a native details whose summary hides the browser's triangle and shows the design chevron", () => {
    const { container } = render(<Disclosure summary="How to read this page">Body text</Disclosure>);
    const summary = container.querySelector("summary") as HTMLElement;
    expect(summary).toHaveTextContent("How to read this page");
    expect(summary.className).toMatch(/list-none/);
    expect(summary.className).toMatch(/webkit-details-marker\]:hidden/);
    expect(summary.className).toMatch(/focus-ring/);
    expect(summary.querySelector("svg")).toHaveAttribute("aria-hidden", "true");
  });

  it("is reached with Tab and opens when its summary is activated", async () => {
    const user = userEvent.setup();
    const { container } = render(<Disclosure summary="How to read this page">Body text</Disclosure>);
    const details = container.querySelector("details") as HTMLDetailsElement;
    expect(details.open).toBe(false);
    await user.tab();
    expect(container.querySelector("summary")).toHaveFocus();
    await user.click(container.querySelector("summary") as HTMLElement);
    expect(details.open).toBe(true);
    expect(screen.getByText("Body text")).toBeVisible();
  });
});
