import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, api } from "../../api.js";
import { byDay, formatRange, zoneLabel } from "../../utils/time.js";
import BookInterview from "./BookInterview.jsx";

const INVITE = { invitation_id: 4, stage: "Technical", duration_minutes: 60, booking: null, reschedules_left: 1 };
const SLOTS = {
  invitation_id: 4,
  stage: "Technical",
  duration_minutes: 60,
  horizon_days: 14,
  slots: [
    { id: 11, stage_id: 2, starts_at: "2026-11-12T10:00:00Z", ends_at: "2026-11-12T11:00:00Z" },
    { id: 12, stage_id: 2, starts_at: "2026-11-12T12:00:00Z", ends_at: "2026-11-12T13:00:00Z" },
    { id: 13, stage_id: 2, starts_at: "2026-11-13T10:00:00Z", ends_at: "2026-11-13T11:00:00Z" },
  ],
};

beforeEach(() => vi.spyOn(api, "candidateSlots").mockResolvedValue(SLOTS));
afterEach(() => vi.restoreAllMocks());

describe("time helpers", () => {
  it("shows UTC times in the named zone and names the zone", () => {
    expect(formatRange("2026-11-12T10:00:00Z", "2026-11-12T11:00:00Z", "Asia/Karachi")).toBe(
      "Thu 12 Nov, 15:00–16:00 (Asia/Karachi, GMT+5)"
    );
    expect(zoneLabel("Asia/Tokyo", "2026-11-12T10:00:00Z")).toBe("Asia/Tokyo (GMT+9)");
  });

  it("groups slots by the day in the candidate's zone", () => {
    // 22:00 UTC on the 12th is already the 13th in Tokyo
    const groups = byDay(
      [
        { starts_at: "2026-11-12T10:00:00Z" },
        { starts_at: "2026-11-12T22:00:00Z" },
      ],
      "Asia/Tokyo"
    );
    expect(groups.map((g) => g.day)).toEqual(["Thursday, 12 November 2026", "Friday, 13 November 2026"]);
  });
});

describe("BookInterview", () => {
  it("lists the open slots in the candidate's zone with the zone named, and books one", async () => {
    vi.spyOn(api, "book").mockResolvedValue({});
    const changed = vi.fn();
    const user = userEvent.setup();
    render(<BookInterview token="tok" interviews={[INVITE]} zone="Asia/Tokyo" onChanged={changed} />);
    expect(screen.getByRole("heading", { name: "Book your interview" })).toBeInTheDocument();
    expect(await screen.findByText("Asia/Tokyo (GMT+9)")).toBeInTheDocument();
    expect(screen.getByText("Thursday, 12 November 2026")).toBeInTheDocument();
    const book = screen.getByRole("button", { name: "Book this time" });
    expect(book).toBeDisabled();
    await user.click(screen.getAllByRole("radio", { name: "19:00–20:00" })[0]); // 10:00 UTC in Tokyo
    await user.click(book);
    expect(api.book).toHaveBeenCalledWith("tok", 4, 11);
    expect(await screen.findByText(/Your interview is booked/)).toBeInTheDocument();
    expect(changed).toHaveBeenCalled();
  });

  it("says when a slot was just taken and reloads the list", async () => {
    vi.spyOn(api, "book").mockRejectedValue(new ApiError("That slot was just taken", 409));
    const user = userEvent.setup();
    render(<BookInterview token="tok" interviews={[INVITE]} zone="Asia/Karachi" />);
    await user.click((await screen.findAllByRole("radio", { name: "15:00–16:00" }))[0]);
    api.candidateSlots.mockResolvedValue({ ...SLOTS, slots: SLOTS.slots.slice(1) });
    await user.click(screen.getByRole("button", { name: "Book this time" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("That slot was just taken");
    await waitFor(() => expect(api.candidateSlots).toHaveBeenCalledTimes(2));
    await waitFor(() => expect(screen.getAllByRole("radio", { name: "15:00–16:00" })).toHaveLength(1));
    expect(screen.getByRole("button", { name: "Book this time" })).toBeDisabled();
  });

  it("says so when there are no open times", async () => {
    api.candidateSlots.mockResolvedValue({ ...SLOTS, slots: [] });
    render(<BookInterview token="tok" interviews={[INVITE]} zone="Asia/Karachi" />);
    expect(await screen.findByText(/no open times in the next 14 days/)).toBeInTheDocument();
  });

  it("shows a booked interview with the calendar file, reschedule and cancel", async () => {
    const booked = {
      ...INVITE,
      booking: { id: 9, starts_at: "2026-11-12T10:00:00Z", ends_at: "2026-11-12T11:00:00Z", can_change: true },
    };
    vi.spyOn(api, "candidateReschedule").mockResolvedValue({});
    const user = userEvent.setup();
    render(<BookInterview token="tok" interviews={[booked]} zone="Asia/Karachi" />);
    expect(screen.getByRole("heading", { name: "Your interview" })).toBeInTheDocument();
    expect(screen.getByText("Thu 12 Nov, 15:00–16:00 (Asia/Karachi, GMT+5)")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Add to calendar (.ics)" })).toHaveAttribute(
      "href",
      "/api/public/applications/status/tok/bookings/9/ics"
    );
    await user.click(screen.getByRole("button", { name: "Reschedule" }));
    await user.click(await screen.findByRole("radio", { name: "17:00–18:00" }));
    await user.click(screen.getByRole("button", { name: "Move my interview here" }));
    expect(api.candidateReschedule).toHaveBeenCalledWith("tok", 9, 12);
  });

  it("offers no changes within 12 hours or after the one reschedule", () => {
    const late = {
      ...INVITE,
      booking: { id: 9, starts_at: "2026-11-12T10:00:00Z", ends_at: "2026-11-12T11:00:00Z", can_change: false },
    };
    const { unmount } = render(<BookInterview token="tok" interviews={[late]} zone="Asia/Karachi" />);
    expect(screen.queryByRole("button", { name: "Reschedule" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Cancel interview" })).not.toBeInTheDocument();
    expect(screen.getByText(/up to 12 hours before the interview/)).toBeInTheDocument();
    unmount();
    const used = { ...late, reschedules_left: 0, booking: { ...late.booking, can_change: true } };
    render(<BookInterview token="tok" interviews={[used]} zone="Asia/Karachi" />);
    expect(screen.queryByRole("button", { name: "Reschedule" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Cancel interview" })).toBeInTheDocument();
  });

  it("cancels after asking", async () => {
    vi.spyOn(api, "candidateCancel").mockResolvedValue({});
    const booked = {
      ...INVITE,
      booking: { id: 9, starts_at: "2026-11-12T10:00:00Z", ends_at: "2026-11-12T11:00:00Z", can_change: true },
    };
    const user = userEvent.setup();
    render(<BookInterview token="tok" interviews={[booked]} zone="Asia/Karachi" />);
    await user.click(screen.getByRole("button", { name: "Cancel interview" }));
    await user.click(screen.getByRole("button", { name: "Yes, cancel it" }));
    expect(api.candidateCancel).toHaveBeenCalledWith("tok", 9);
  });
});
