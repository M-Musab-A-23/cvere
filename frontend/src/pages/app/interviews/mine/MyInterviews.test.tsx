import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../../../../api.js";
import { renderPage, signInAs } from "../../testing";
import MyInterviews from "./MyInterviews";
import { groupByDay, scorecardBadge, split, type MyInterview } from "./interviewDays";

const row = (id: number, starts: string, extra: Partial<MyInterview> = {}): MyInterview => ({
  id,
  label: `CV-0000${id}`,
  stage: "Technical",
  job_title: "Backend engineer",
  starts_at: starts,
  ends_at: starts.replace("T10", "T11"),
  kit_ready: true,
  scorecard_status: null,
  ...extra,
});

const DATA = {
  time_zone: "Asia/Karachi",
  today: [row(31, "2026-11-16T10:00:00Z")],
  upcoming: [row(32, "2026-11-18T10:00:00Z", { scorecard_status: "draft" }), row(33, "2026-11-18T10:30:00Z", { kit_ready: false })],
  past: [row(30, "2026-11-10T10:00:00Z", { scorecard_status: "submitted" })],
};

const show = () => renderPage(<MyInterviews />, { path: "/app/interviews" });

beforeEach(() => {
  signInAs("interviewer", { id: 7 });
  vi.spyOn(api, "jobs").mockResolvedValue([] as never);
  vi.spyOn(api, "slots").mockResolvedValue({ slots: [] } as never);
});
afterEach(() => vi.restoreAllMocks());

describe("my interviews helpers", () => {
  it("groups by day in the time zone and keeps the order", () => {
    const groups = groupByDay(DATA.upcoming, "Asia/Karachi");
    expect(groups).toHaveLength(1);
    expect(groups[0].day).toMatch(/Wednesday,? 18 November 2026/);
    expect(groups[0].rows.map((r) => r.id)).toEqual([32, 33]);
  });

  it("counts today as upcoming", () => {
    expect(split(DATA).upcoming.map((r) => r.id)).toEqual([31, 32, 33]);
    expect(split(DATA).past.map((r) => r.id)).toEqual([30]);
  });

  it("names the scorecard status, with a missing one neutral", () => {
    expect(scorecardBadge("submitted")).toEqual({ label: "Scorecard submitted", tone: "success" });
    expect(scorecardBadge("draft").tone).toBe("info");
    expect(scorecardBadge(null)).toEqual({ label: "No scorecard yet", tone: "neutral" });
  });
});

describe("MyInterviews", () => {
  it("shows a skeleton while loading", () => {
    vi.spyOn(api, "myInterviews").mockReturnValue(new Promise(() => undefined));
    show();
    expect(screen.getByRole("status", { name: "Loading interviews" })).toBeInTheDocument();
  });

  it("shows an error and loads again at once on retry", async () => {
    const spy = vi.spyOn(api, "myInterviews").mockRejectedValueOnce(new Error("Boom"));
    const user = userEvent.setup();
    show();
    expect(await screen.findByText("Boom")).toBeInTheDocument();
    spy.mockReturnValue(new Promise(() => undefined));
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(screen.getByRole("status", { name: "Loading interviews" })).toBeInTheDocument();
  });

  it("splits upcoming and past, groups by day and shows each scorecard status", async () => {
    vi.spyOn(api, "myInterviews").mockResolvedValue(DATA as never);
    show();
    const upcoming = await screen.findByRole("region", { name: "Upcoming" });
    expect(within(upcoming).getAllByRole("region").map((r) => r.getAttribute("aria-label"))).toEqual([
      expect.stringMatching(/16 November/),
      expect.stringMatching(/18 November/),
    ]);
    expect(within(upcoming).getByRole("link", { name: "CV-000031 · Technical" })).toHaveAttribute("href", "/app/interviews/31");
    expect(within(upcoming).getByText("Scorecard draft")).toBeInTheDocument();
    expect(within(upcoming).getByText("Kit not ready")).toBeInTheDocument();
    const past = screen.getByRole("region", { name: "Past" });
    expect(within(past).getByText("Scorecard submitted")).toBeInTheDocument();
  });

  it("says when there are no interviews and keeps the availability", async () => {
    vi.spyOn(api, "myInterviews").mockResolvedValue({ time_zone: "Asia/Karachi", today: [], upcoming: [], past: [] } as never);
    show();
    expect(await screen.findByText("No interviews yet")).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "My availability" })).toBeInTheDocument();
  });
});
