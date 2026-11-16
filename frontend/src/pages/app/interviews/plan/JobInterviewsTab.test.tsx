import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../../../../api.js";
import { ToastProvider } from "../../../../components/ui/Toast";
import { JobInterviewsTab } from "./JobInterviewsTab";

const DIMS = [
  { key: "api", name: "API development", interview: true, must_have: true },
  { key: "talk", name: "Communication", interview: true },
];
const PEOPLE = [
  { id: 4, full_name: "Ines Interviewer", email: "ines@example.com" },
  { id: 5, full_name: "Omar Panel", email: "omar@example.com" },
];
const stage = (id: number, position: number, name: string) => ({
  id,
  name,
  position,
  duration_minutes: 45,
  dimension_keys: ["api"],
  interviewers: [PEOPLE[0]],
});

function mockPlan(stages = [stage(1, 1, "Technical"), stage(2, 2, "Culture")]) {
  vi.spyOn(api, "interviewPlan").mockResolvedValue({ dimensions: DIMS, stages, duration_range: [15, 180] } as never);
  vi.spyOn(api, "jobInterviewers").mockResolvedValue({ assigned: PEOPLE, available: [{ id: 6, full_name: "Pat New" }] } as never);
}

const show = () =>
  render(
    <ToastProvider>
      <JobInterviewsTab jobId={3} />
    </ToastProvider>
  );

beforeEach(() => mockPlan());
afterEach(() => vi.restoreAllMocks());

describe("the job's interview plan", () => {
  it("lists the stages in order with what they cover and who interviews", async () => {
    show();
    const list = await screen.findByRole("list", { name: "Stages" });
    const items = within(list).getAllByRole("listitem");
    expect(items[0]).toHaveTextContent("1. Technical");
    expect(items[0]).toHaveTextContent("Covers: API development");
    expect(items[0]).toHaveTextContent("Interviewers: Ines Interviewer");
  });

  it("adds a stage with its interviewers", async () => {
    vi.spyOn(api, "createStage").mockResolvedValue({} as never);
    const user = userEvent.setup();
    show();
    await user.click(await screen.findByRole("button", { name: "Add stage" }));
    const form = screen.getByRole("form", { name: "Interview stage" });
    await user.type(within(form).getByLabelText("Stage name"), "Pairing");
    await user.click(within(form).getByRole("checkbox", { name: "Omar Panel" }));
    await user.click(within(form).getByRole("button", { name: "Save stage" }));
    await waitFor(() =>
      expect(api.createStage).toHaveBeenCalledWith(3, expect.objectContaining({ name: "Pairing", interviewer_ids: [5], dimension_keys: ["api", "talk"] }))
    );
    expect(await screen.findByText("Stage added")).toBeInTheDocument();
  });

  it("asks before deleting a stage", async () => {
    vi.spyOn(api, "deleteStage").mockResolvedValue({} as never);
    const user = userEvent.setup();
    show();
    await user.click(await screen.findByRole("button", { name: "Delete Culture" }));
    expect(api.deleteStage).not.toHaveBeenCalled();
    const dialog = screen.getByRole("dialog", { name: "Delete this stage" });
    await user.click(within(dialog).getByRole("button", { name: "Delete stage" }));
    await waitFor(() => expect(api.deleteStage).toHaveBeenCalledWith(2));
  });

  it("reorders by swapping the positions of a stage and its neighbour", async () => {
    vi.spyOn(api, "updateStage").mockResolvedValue({} as never);
    const user = userEvent.setup();
    show();
    expect(await screen.findByRole("button", { name: "Move Technical up" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Move Culture down" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Move Culture up" }));
    await waitFor(() => expect(api.updateStage).toHaveBeenCalledTimes(2));
    expect(api.updateStage).toHaveBeenNthCalledWith(1, 2, expect.objectContaining({ name: "Culture", position: 1 }));
    expect(api.updateStage).toHaveBeenNthCalledWith(2, 1, expect.objectContaining({ name: "Technical", position: 2 }));
  });

  it("assigns an interviewer to the job and reloads the plan", async () => {
    vi.spyOn(api, "assignInterviewer").mockResolvedValue({} as never);
    const user = userEvent.setup();
    show();
    await user.selectOptions(await screen.findByLabelText("Interviewer to assign"), "6");
    await user.click(screen.getByRole("button", { name: "Assign" }));
    await waitFor(() => expect(api.assignInterviewer).toHaveBeenCalledWith(3, 6));
    await waitFor(() => expect(api.interviewPlan).toHaveBeenCalledTimes(2));
  });

  it("says to approve a rubric before planning", async () => {
    vi.spyOn(api, "interviewPlan").mockResolvedValue({ dimensions: [], stages: [], duration_range: [15, 180] } as never);
    show();
    expect(await screen.findByText("Approve a rubric first")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Add stage" })).not.toBeInTheDocument();
  });

  it("shows an empty state when there are no stages", async () => {
    mockPlan([]);
    show();
    expect(await screen.findByText("No stages yet")).toBeInTheDocument();
  });
});
