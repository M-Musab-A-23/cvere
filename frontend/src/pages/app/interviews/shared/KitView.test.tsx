import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { KitView } from "./KitView";
import type { Kit } from "./types";

const kit = (extra: Partial<Kit> = {}): Kit => ({
  id: 1,
  status: "ready",
  version: 2,
  source: "llm",
  seconds: 12,
  dimensions: [
    {
      key: "backend",
      name: "Backend",
      anchors: { "1": "Basic", "5": "Expert" },
      questions: [
        {
          id: "q1",
          text: "Walk me through the Shop project.",
          purpose: "verify a claim",
          claim_id: "proj-1",
          claim_text: "Built a project called Shop.",
          strong_answer: "Names the trade-offs.",
        },
      ],
    },
  ],
  notes: ["One claim could not be checked."],
  ...extra,
});

describe("KitView", () => {
  it("shows the questions with their purpose, claim and strong answer", () => {
    render(<KitView kit={kit()} />);
    expect(screen.getByText("Walk me through the Shop project.")).toBeInTheDocument();
    expect(screen.getByText("verify a claim")).toBeInTheDocument();
    expect(screen.getByText("proj-1")).toBeInTheDocument();
    expect(screen.getByText(/Names the trade-offs/)).toBeInTheDocument();
    expect(screen.getByText(/Version 2/)).toBeInTheDocument();
  });

  it("shows the anchors only when asked", () => {
    const { rerender } = render(<KitView kit={kit()} />);
    expect(screen.queryByRole("list", { name: "Backend anchors" })).not.toBeInTheDocument();
    rerender(<KitView kit={kit()} showAnchors />);
    expect(screen.getByRole("list", { name: "Backend anchors" })).toBeInTheDocument();
  });

  it("warns that a stale kit may be out of date", () => {
    render(<KitView kit={kit({ stale: true })} />);
    expect(screen.getByText("Kit may be out of date, regenerate")).toBeInTheDocument();
  });

  it("says the kit is being prepared, with the queue position", () => {
    render(<KitView kit={kit({ status: "generating", job_status: "queued", queue_position: 3 })} />);
    expect(screen.getByRole("status")).toHaveTextContent("Preparing the interview kit (queued, position 3)");
  });

  it("shows why a kit failed as an alert", () => {
    render(<KitView kit={kit({ status: "failed", error: "Model offline" })} />);
    expect(screen.getByRole("alert")).toHaveTextContent("Model offline");
  });

  it("offers editing only to those who can save, and saves the edited questions", async () => {
    const onSave = vi.fn().mockResolvedValue(undefined);
    const { rerender } = render(<KitView kit={kit()} />);
    expect(screen.queryByRole("button", { name: "Edit questions" })).not.toBeInTheDocument();
    rerender(<KitView kit={kit()} onSave={onSave} />);
    await userEvent.click(screen.getByRole("button", { name: "Edit questions" }));
    const box = screen.getByLabelText("Question 1 of Backend");
    await userEvent.clear(box);
    await userEvent.type(box, "What broke?");
    await userEvent.click(screen.getByRole("button", { name: "Save as a new version" }));
    expect(onSave).toHaveBeenCalledTimes(1);
    expect(onSave.mock.calls[0][0][0].questions[0].text).toBe("What broke?");
  });

  it("shows a save error and stays in the editor", async () => {
    const onSave = vi.fn().mockRejectedValue(new Error("Stale kit"));
    render(<KitView kit={kit()} onSave={onSave} />);
    await userEvent.click(screen.getByRole("button", { name: "Edit questions" }));
    await userEvent.click(screen.getByRole("button", { name: "Save as a new version" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Stale kit");
  });
});
