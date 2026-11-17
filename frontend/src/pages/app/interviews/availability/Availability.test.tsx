import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../../../../api.js";
import { ToastProvider } from "../../../../components/ui/Toast";
import { signInAs } from "../../testing";
import { Availability } from "./Availability";
import { SlotForm } from "./SlotForm";
import { offsetMinutes, slotProblem, windowOf, type SlotForm as Form } from "./slotRules";

const NOW = Date.parse("2026-11-16T06:00:00Z"); // 11:00 in Karachi
const form = (extra: Partial<Form> = {}): Form => ({
  stage_id: "2",
  date: "2026-11-20",
  start: "10:00",
  end: "11:00",
  time_zone: "Asia/Karachi",
  split: false,
  ...extra,
});
const EXISTING = [{ id: 1, starts_at: "2026-11-20T05:00:00Z", ends_at: "2026-11-20T06:00:00Z" }]; // 10:00 to 11:00 in Karachi
const STAGES = [{ id: 2, name: "Technical", duration_minutes: 45, job_title: "Backend engineer" }];

afterEach(() => vi.restoreAllMocks());

describe("slot rules", () => {
  it("reads the time zone's offset", () => {
    expect(offsetMinutes("2026-11-20", "Asia/Karachi")).toBe(300);
    expect(offsetMinutes("2026-11-20", "UTC")).toBe(0);
  });

  it("turns the window into UTC instants in the chosen zone", () => {
    expect(windowOf(form())).toEqual({ start: Date.parse("2026-11-20T05:00:00Z"), end: Date.parse("2026-11-20T06:00:00Z") });
  });

  it("accepts a future window that overlaps nothing", () => {
    expect(slotProblem(form({ start: "12:00", end: "13:00" }), EXISTING, NOW)).toBeNull();
  });

  it("refuses a window in the past", () => {
    expect(slotProblem(form({ date: "2026-11-16", start: "09:00", end: "10:00" }), [], NOW)).toMatch(/already passed/);
  });

  it("refuses a window that overlaps a published slot, but not one that only touches it", () => {
    expect(slotProblem(form({ start: "10:30", end: "11:30" }), EXISTING, NOW)).toMatch(/overlaps a slot/);
    expect(slotProblem(form({ start: "11:00", end: "12:00" }), EXISTING, NOW)).toBeNull();
  });

  it("refuses an end before the start", () => {
    expect(slotProblem(form({ start: "12:00", end: "11:00" }), [], NOW)).toMatch(/end time must be after/);
  });
});

describe("SlotForm", () => {
  const setup = (onPublished = vi.fn()) => {
    render(
      <ToastProvider>
        <SlotForm stages={STAGES} existing={EXISTING} onPublished={onPublished} now={() => NOW} />
      </ToastProvider>
    );
    return onPublished;
  };

  it("does not send an overlapping window, and says why", async () => {
    const publish = vi.spyOn(api, "publishSlots");
    const user = userEvent.setup();
    setup();
    await user.type(screen.getByLabelText("Date"), "2026-11-20");
    await user.click(screen.getByRole("button", { name: "Publish" }));
    expect(publish).not.toHaveBeenCalled();
    expect(screen.getByRole("alert")).toHaveTextContent("overlaps a slot you have already published");
  });

  it("does not send a past window, and says why", async () => {
    const publish = vi.spyOn(api, "publishSlots");
    const user = userEvent.setup();
    setup();
    await user.type(screen.getByLabelText("Date"), "2026-11-10");
    await user.click(screen.getByRole("button", { name: "Publish" }));
    expect(publish).not.toHaveBeenCalled();
    expect(screen.getByRole("alert")).toHaveTextContent("already passed");
  });

  it("publishes a valid window", async () => {
    vi.spyOn(api, "publishSlots").mockResolvedValue([{}, {}] as never);
    const user = userEvent.setup();
    const onPublished = setup();
    await user.type(screen.getByLabelText("Date"), "2026-11-21");
    await user.click(screen.getByRole("checkbox", { name: /Cut this window/ }));
    await user.click(screen.getByRole("button", { name: "Publish" }));
    await waitFor(() => expect(onPublished).toHaveBeenCalledWith(2));
    expect(api.publishSlots).toHaveBeenCalledWith({ stage_id: 2, start: "2026-11-21T10:00", end: "2026-11-21T11:00", time_zone: "Asia/Karachi", split: true });
  });
});

describe("Availability", () => {
  beforeEach(() => {
    signInAs("interviewer", { id: 4 });
    vi.spyOn(api, "jobs").mockResolvedValue([{ id: 3, title: "Backend engineer" }] as never);
    vi.spyOn(api, "interviewPlan").mockResolvedValue({
      stages: [{ id: 2, name: "Technical", position: 1, duration_minutes: 45, dimension_keys: [], interviewers: [{ id: 4, full_name: "Ines" }] }],
    } as never);
  });

  it("saves with a toast and lists the slots, keeping a booked one", async () => {
    const slots = vi.spyOn(api, "slots").mockResolvedValue({
      slots: [
        { id: 1, starts_at: "2030-11-20T05:00:00Z", ends_at: "2030-11-20T06:00:00Z", job_title: "Backend engineer", stage: "Technical", booking: null },
        { id: 2, starts_at: "2030-11-21T05:00:00Z", ends_at: "2030-11-21T06:00:00Z", job_title: "Backend engineer", stage: "Technical", booking: { label: "CV-000009" } },
      ],
    } as never);
    vi.spyOn(api, "publishSlots").mockResolvedValue([{}] as never);
    vi.spyOn(api, "deleteSlot").mockResolvedValue({} as never);
    const user = userEvent.setup();
    render(
      <ToastProvider>
        <Availability />
      </ToastProvider>
    );
    const list = await screen.findByRole("list", { name: "Upcoming slots" });
    expect(within(list).getByText("Booked: CV-000009")).toBeInTheDocument();
    expect(within(list).getAllByRole("button", { name: /Remove the slot/ })).toHaveLength(1);
    await user.type(screen.getByLabelText("Date"), "2030-12-01");
    await user.click(screen.getByRole("button", { name: "Publish" }));
    expect(await screen.findByText("1 slot published")).toBeInTheDocument();
    await waitFor(() => expect(slots).toHaveBeenCalledTimes(2));
    await user.click(within(list).getByRole("button", { name: /Remove the slot/ }));
    await waitFor(() => expect(api.deleteSlot).toHaveBeenCalledWith(1));
  });

  it("says when the person sits on no stage", async () => {
    vi.spyOn(api, "interviewPlan").mockResolvedValue({ stages: [] } as never);
    vi.spyOn(api, "slots").mockResolvedValue({ slots: [] } as never);
    render(
      <ToastProvider>
        <Availability />
      </ToastProvider>
    );
    expect(await screen.findByText("You do not sit on any interview stage yet.")).toBeInTheDocument();
    expect(screen.getByText("Ask a recruiter to add you to a stage.")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Open the jobs" })).not.toBeInTheDocument();
  });

  it("points staff who sit on no stage to the jobs, where interviewers are chosen", async () => {
    signInAs("admin", { id: 1 });
    vi.spyOn(api, "interviewPlan").mockResolvedValue({ stages: [] } as never);
    vi.spyOn(api, "slots").mockResolvedValue({ slots: [] } as never);
    render(
      <MemoryRouter>
        <ToastProvider>
          <Availability />
        </ToastProvider>
      </MemoryRouter>
    );
    expect(await screen.findByText("You do not sit on any interview stage yet.")).toBeInTheDocument();
    expect(screen.getByText("Interviewers are chosen on each job's Interviews tab.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open the jobs" })).toHaveAttribute("href", "/app/jobs");
  });
});
