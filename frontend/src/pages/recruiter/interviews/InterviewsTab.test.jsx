import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../../../api.js";
import { InterviewersPanel } from "./InterviewsTab.jsx";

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
