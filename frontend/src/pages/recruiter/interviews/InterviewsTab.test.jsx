import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../../../api.js";
import { InterviewersPanel, PlanPanel } from "./InterviewsTab.jsx";
import { emptyStage, stageProblem } from "./StageEditor.jsx";

const IRA = { id: 7, full_name: "Ira Khan", email: "ira@example.com" };
const OMAR = { id: 8, full_name: "Omar Ali", email: "omar@example.com" };

beforeEach(() => {
  vi.spyOn(api, "jobInterviewers").mockResolvedValue({ assigned: [{ ...IRA, is_active: true }], available: [OMAR] });
});
afterEach(() => vi.restoreAllMocks());

describe("InterviewersPanel", () => {
  it("lists the assigned interviewers and assigns another", async () => {
    vi.spyOn(api, "assignInterviewer").mockResolvedValue({});
    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <InterviewersPanel jobId={3} />
      </MemoryRouter>
    );
    expect(await screen.findByText("Ira Khan")).toBeInTheDocument();
    const assign = screen.getByRole("button", { name: "Assign" });
    expect(assign).toBeDisabled();
    await user.selectOptions(screen.getByRole("combobox", { name: "Interviewer to assign" }), "Omar Ali");
    await user.click(assign);
    expect(api.assignInterviewer).toHaveBeenCalledWith(3, 8);
    await waitFor(() => expect(api.jobInterviewers).toHaveBeenCalledTimes(2));
  });

  it("removes an interviewer", async () => {
    vi.spyOn(api, "removeInterviewer").mockResolvedValue({});
    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <InterviewersPanel jobId={3} />
      </MemoryRouter>
    );
    await user.click(await screen.findByRole("button", { name: "Remove Ira Khan" }));
    expect(api.removeInterviewer).toHaveBeenCalledWith(3, 7);
  });
});

const DIMENSIONS = [
  { key: "python", name: "Python", interview: false, must_have: true, anchors: [] },
  { key: "design", name: "System design", interview: true, must_have: false, anchors: [] },
  { key: "talk", name: "Communication", interview: true, must_have: false, anchors: [] },
];

describe("stage rules", () => {
  it("preselects the dimensions with interview evidence", () => {
    expect(emptyStage(DIMENSIONS).dimension_keys).toEqual(["design", "talk"]);
  });

  it("needs a name, 15 to 180 minutes, a dimension and an interviewer", () => {
    const ok = { name: "Tech", duration_minutes: 60, dimension_keys: ["python"], interviewer_ids: [7] };
    expect(stageProblem(ok)).toBeNull();
    expect(stageProblem({ ...ok, name: " " })).toMatch(/name/);
    expect(stageProblem({ ...ok, duration_minutes: 14 })).toMatch(/15 to 180/);
    expect(stageProblem({ ...ok, duration_minutes: 181 })).toMatch(/15 to 180/);
    expect(stageProblem({ ...ok, dimension_keys: [] })).toMatch(/dimension/);
    expect(stageProblem({ ...ok, interviewer_ids: [] })).toMatch(/interviewer/);
  });
});

describe("PlanPanel", () => {
  it("adds a stage with the interview dimensions preselected", async () => {
    vi.spyOn(api, "interviewPlan").mockResolvedValue({ job_id: 3, stages: [], dimensions: DIMENSIONS, duration_range: [15, 180] });
    vi.spyOn(api, "createStage").mockResolvedValue({});
    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <PlanPanel jobId={3} />
      </MemoryRouter>
    );
    await user.click(await screen.findByRole("button", { name: "Add stage" }));
    expect(screen.getByRole("checkbox", { name: /System design/ })).toBeChecked();
    expect(screen.getByRole("checkbox", { name: /Python/ })).not.toBeChecked();
    await user.type(screen.getByLabelText(/Stage name/), "Technical");
    await user.click(screen.getByRole("button", { name: "Save stage" }));
    expect(await screen.findByText("Choose at least one interviewer.")).toBeInTheDocument();
    expect(api.createStage).not.toHaveBeenCalled();
    await user.click(screen.getByRole("checkbox", { name: "Ira Khan" }));
    await user.click(screen.getByRole("button", { name: "Save stage" }));
    expect(api.createStage).toHaveBeenCalledWith(3, {
      name: "Technical",
      duration_minutes: 60,
      dimension_keys: ["design", "talk"],
      interviewer_ids: [7],
    });
  });

  it("lists the stages in order with what they cover", async () => {
    vi.spyOn(api, "interviewPlan").mockResolvedValue({
      job_id: 3,
      dimensions: DIMENSIONS,
      duration_range: [15, 180],
      stages: [
        { id: 1, name: "Technical", position: 1, duration_minutes: 60, dimension_keys: ["python"], interviewers: [IRA] },
        { id: 2, name: "Team fit", position: 2, duration_minutes: 30, dimension_keys: ["talk"], interviewers: [IRA] },
      ],
    });
    render(
      <MemoryRouter>
        <PlanPanel jobId={3} />
      </MemoryRouter>
    );
    expect(await screen.findByRole("heading", { name: /1\. Technical/ })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /2\. Team fit/ })).toBeInTheDocument();
    expect(screen.getByText("Communication")).toBeInTheDocument();
  });
});
