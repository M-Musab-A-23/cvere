import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { BoardError } from "./BoardError";
import { BoardSkeleton } from "./BoardSkeleton";

describe("BoardSkeleton", () => {
  it("is announced once as loading and has a placeholder per lane", () => {
    render(<BoardSkeleton />);
    expect(screen.getByRole("status", { name: "Loading the board" })).toBeInTheDocument();
    expect(screen.getAllByTestId("lane-skeleton")).toHaveLength(4);
  });

  it("can show another number of lanes", () => {
    render(<BoardSkeleton lanes={6} />);
    expect(screen.getAllByTestId("lane-skeleton")).toHaveLength(6);
  });
});

describe("BoardError", () => {
  it("shows the message as an alert and asks again on Try again", async () => {
    const retry = vi.fn();
    render(<BoardError message="Server is down" onRetry={retry} />);
    expect(screen.getByRole("alert")).toHaveTextContent("The board could not be loaded");
    expect(screen.getByRole("alert")).toHaveTextContent("Server is down");
    await userEvent.setup().click(screen.getByRole("button", { name: "Try again" }));
    expect(retry).toHaveBeenCalledTimes(1);
  });
});
