import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useParams } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../../../api.js";
import { JobSwitcher } from "./JobSwitcher";
import type { JobSummary } from "./types";

function job(id: number, title: string, status: JobSummary["status"], published: string | null): JobSummary {
  return { id, title, status, created_at: "2026-01-01T00:00:00", published_at: published };
}

const JOBS = [
  job(1, "Lecturer in Computing", "open", "2026-03-01T00:00:00"),
  job(2, "Draft role", "draft", null),
  job(3, "Lab Assistant", "open", "2026-05-01T00:00:00"),
  job(4, "Old role", "closed", "2026-02-01T00:00:00"),
];

function Where() {
  return <p>At board {useParams().jobId}</p>;
}

function renderSwitcher(jobId = 1, title = "Lecturer in Computing") {
  return render(
    <MemoryRouter initialEntries={[`/app/jobs/${jobId}/board`]}>
      <Routes>
        <Route
          path="/app/jobs/:jobId/board"
          element={
            <>
              <JobSwitcher jobId={jobId} title={title} />
              <Where />
            </>
          }
        />
      </Routes>
    </MemoryRouter>
  );
}

beforeEach(() => {
  vi.spyOn(api, "jobs").mockResolvedValue(JOBS);
});
afterEach(() => vi.restoreAllMocks());

describe("JobSwitcher", () => {
  it("lists the open jobs only, newest first, with the current one selected", async () => {
    renderSwitcher();
    const select = await screen.findByRole("combobox", { name: "Job" });
    await vi.waitFor(() => expect(screen.getAllByRole("option").map((o) => o.textContent)).toEqual(["Lab Assistant", "Lecturer in Computing"]));
    expect(select).toHaveValue("1");
  });

  it("changes the URL to the board of the job chosen", async () => {
    renderSwitcher();
    const select = await screen.findByRole("combobox", { name: "Job" });
    await vi.waitFor(() => expect(screen.getAllByRole("option")).toHaveLength(2));
    await userEvent.setup().selectOptions(select, "Lab Assistant");
    expect(await screen.findByText("At board 3")).toBeInTheDocument();
  });

  it("keeps the job on screen in the list even when it is closed", async () => {
    renderSwitcher(4, "Old role");
    await vi.waitFor(() => expect(screen.getAllByRole("option").map((o) => o.textContent)).toEqual(["Old role", "Lab Assistant", "Lecturer in Computing"]));
    expect(screen.getByRole("combobox", { name: "Job" })).toHaveValue("4");
  });

  it("shows the current job while the list is still loading", () => {
    (api.jobs as unknown as ReturnType<typeof vi.fn>).mockReturnValue(new Promise(() => {}));
    renderSwitcher();
    expect(screen.getByRole("combobox", { name: "Job" })).toHaveValue("1");
    expect(screen.getByRole("option", { name: "Lecturer in Computing" })).toBeInTheDocument();
  });
});
