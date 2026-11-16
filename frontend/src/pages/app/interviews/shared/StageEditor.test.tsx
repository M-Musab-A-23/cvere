import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { StageEditor } from "./StageEditor";
import { emptyStage, stageProblem } from "./stage";

const DIMS = [
  { key: "backend", name: "Backend", interview: true, must_have: true },
  { key: "teamwork", name: "Teamwork", interview: false },
];
const PEOPLE = [
  { id: 4, full_name: "Ines Interviewer" },
  { id: 5, full_name: "Omar Panel" },
];

describe("stage rules", () => {
  it("starts with the interview-evidence dimensions chosen", () => {
    expect(emptyStage(DIMS).dimension_keys).toEqual(["backend"]);
  });

  it("explains what is missing, in order", () => {
    const stage = emptyStage(DIMS);
    expect(stageProblem(stage)).toBe("Give the stage a name.");
    stage.name = "Technical";
    expect(stageProblem(stage)).toBe("Choose at least one interviewer.");
    stage.interviewer_ids = [4];
    expect(stageProblem(stage)).toBeNull();
    expect(stageProblem({ ...stage, duration_minutes: 5 })).toBe("The duration must be 15 to 180 minutes.");
    expect(stageProblem({ ...stage, dimension_keys: [] })).toBe("Choose at least one dimension.");
  });
});

describe("StageEditor", () => {
  const setup = (onSave = vi.fn().mockResolvedValue(undefined)) => {
    render(
      <StageEditor initial={emptyStage(DIMS)} dimensions={DIMS} interviewers={PEOPLE} durationRange={[15, 180]} onSave={onSave} onCancel={() => undefined} />
    );
    return onSave;
  };

  it("does not save an incomplete stage and focuses the name", async () => {
    const onSave = setup();
    await userEvent.click(screen.getByRole("button", { name: "Save stage" }));
    expect(onSave).not.toHaveBeenCalled();
    expect(screen.getByRole("alert")).toHaveTextContent("Give the stage a name.");
    expect(screen.getByLabelText("Stage name")).toHaveFocus();
  });

  it("saves the name, the length, the dimensions and the interviewers", async () => {
    const onSave = setup();
    await userEvent.type(screen.getByLabelText("Stage name"), "  Technical ");
    await userEvent.click(screen.getByRole("checkbox", { name: /Teamwork/ }));
    await userEvent.click(screen.getByRole("checkbox", { name: "Omar Panel" }));
    await userEvent.click(screen.getByRole("button", { name: "Save stage" }));
    await waitFor(() => expect(onSave).toHaveBeenCalled());
    expect(onSave.mock.calls[0][0]).toMatchObject({
      name: "Technical",
      duration_minutes: 60,
      dimension_keys: ["backend", "teamwork"],
      interviewer_ids: [5],
    });
  });

  it("shows the server's message when saving fails", async () => {
    setup(vi.fn().mockRejectedValue(new Error("Stage name already used")));
    await userEvent.type(screen.getByLabelText("Stage name"), "Technical");
    await userEvent.click(screen.getByRole("checkbox", { name: "Ines Interviewer" }));
    await userEvent.click(screen.getByRole("button", { name: "Save stage" }));
    expect(await screen.findByText("Stage name already used")).toBeInTheDocument();
  });

  it("says to assign interviewers to the job first when there are none", () => {
    render(<StageEditor initial={emptyStage(DIMS)} dimensions={DIMS} interviewers={[]} durationRange={[15, 180]} onSave={vi.fn()} onCancel={() => undefined} />);
    expect(screen.getByText("Assign interviewers to the job first.")).toBeInTheDocument();
  });
});
