import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Toast, ToastProvider, useToast } from "./Toast";

function Trigger({ onAction }: { onAction?: () => void }) {
  const { show } = useToast();
  return (
    <>
      <button onClick={() => show({ message: "CV-000001 moved to Shortlisted.", actionLabel: "Undo", onAction })}>ok</button>
      <button onClick={() => show({ message: "CV-000002 was not moved.", tone: "danger" })}>fail</button>
    </>
  );
}

afterEach(() => vi.useRealTimers());

describe("Toast", () => {
  it("shows the message and an action", () => {
    render(<Toast message="Saved" actionLabel="Undo" />);
    expect(screen.getByText("Saved")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Undo" })).toBeInTheDocument();
  });

  it("uses a warning sign instead of the tick for the danger tone", () => {
    const { container, rerender } = render(<Toast message="Saved" />);
    const success = container.querySelector("svg")?.getAttribute("class");
    rerender(<Toast message="Not saved" tone="danger" />);
    expect(container.querySelector("svg")?.getAttribute("class")).not.toBe(success);
    expect(container.querySelector("span")).toHaveClass("bg-[#fca5a5]");
  });
});

describe("ToastProvider", () => {
  it("announces a toast in a polite status region and runs the action once, then dismisses it", async () => {
    const onAction = vi.fn();
    render(
      <ToastProvider>
        <Trigger onAction={onAction} />
      </ToastProvider>
    );
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "ok" }));
    expect(screen.getByRole("status")).toHaveAttribute("aria-live", "polite");
    expect(screen.getByRole("status")).toHaveTextContent("CV-000001 moved to Shortlisted.");
    await user.click(screen.getByRole("button", { name: "Undo" }));
    expect(onAction).toHaveBeenCalledTimes(1);
    await vi.waitFor(() => expect(screen.queryByText("CV-000001 moved to Shortlisted.")).not.toBeInTheDocument());
  });

  it("removes a toast after a few seconds", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    render(
      <ToastProvider>
        <Trigger />
      </ToastProvider>
    );
    await userEvent.setup({ advanceTimers: vi.advanceTimersByTime }).click(screen.getByRole("button", { name: "fail" }));
    expect(screen.getByText("CV-000002 was not moved.")).toBeInTheDocument();
    await act(async () => {
      vi.advanceTimersByTime(7000);
    });
    await vi.waitFor(() => expect(screen.queryByText("CV-000002 was not moved.")).not.toBeInTheDocument());
  });

  it("refuses to be used outside a provider", () => {
    const spy = vi.spyOn(console, "error").mockImplementation(() => {});
    expect(() => render(<Trigger />)).toThrow("useToast must be used inside ToastProvider");
    spy.mockRestore();
  });
});
