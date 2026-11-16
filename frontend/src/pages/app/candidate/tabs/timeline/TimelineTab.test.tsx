import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../../../../../api.js";
import { iconNames } from "../../../../../components/ui/Icon";
import { TimelineTab } from "./TimelineTab";
import { isIdentityReveal, timelineIcon } from "./timelineIcons";

const entry = (id: number, action: string, text: string, actor = "Rae Recruiter") => ({
  id,
  at: "2026-11-16T09:00:00",
  actor,
  action,
  text,
});

afterEach(() => vi.restoreAllMocks());

describe("timelineIcon", () => {
  it.each([
    ["application_created", "upload"],
    ["stage_changed", "git-branch"],
    ["candidate_shortlisted", "git-branch"],
    ["assessment_completed", "cpu"],
    ["verification_started", "shield-check"],
    ["interview_booked", "calendar"],
    ["interview_kit_generated", "book-open"],
    ["scorecard_submitted", "check-circle"],
    ["scorecard_lint_warning", "alert-triangle"],
    ["decision_proposed", "scale"],
    ["offer_sent", "mail"],
    ["note_added", "message"],
    ["identity_revealed", "eye"],
    ["cv_parsed", "file-text"],
    ["something_new", "activity"],
  ])("maps %s to %s", (action, icon) => {
    expect(timelineIcon(action)).toBe(icon);
  });

  it("only maps to icons the Icon wrapper has", () => {
    for (const action of ["application_created", "decision_x", "offer_x", "review_x", "feedback_x", "anything"]) {
      expect(iconNames).toContain(timelineIcon(action));
    }
  });

  it("knows an identity reveal", () => {
    expect(isIdentityReveal("identity_revealed")).toBe(true);
    expect(isIdentityReveal("cv_viewed")).toBe(false);
  });
});

describe("TimelineTab", () => {
  it("shows each event with its text, the actor and a relative time with the exact time on hover", async () => {
    vi.spyOn(api, "timeline").mockResolvedValue([
      entry(1, "application_created", "Application received from the candidate", "candidate"),
      entry(2, "candidate_shortlisted", "Shortlisted by Rae Recruiter"),
    ] as never);
    render(<TimelineTab applicationId="7" />);
    const list = await screen.findByRole("list", { name: "Timeline" });
    const items = within(list).getAllByRole("listitem");
    expect(items).toHaveLength(2);
    expect(items[0]).toHaveTextContent("Application received from the candidate");
    expect(items[0]).not.toHaveTextContent("candidate ·");
    expect(items[1]).toHaveTextContent("Rae Recruiter ·");
    expect(items[1].querySelector("time")?.getAttribute("title")).not.toBe("");
  });

  it("always shows an identity reveal, marked", async () => {
    vi.spyOn(api, "timeline").mockResolvedValue([entry(3, "identity_revealed", "Identity shown to Rae Recruiter")] as never);
    render(<TimelineTab applicationId="7" />);
    const item = await screen.findByText("Identity shown to Rae Recruiter");
    expect(item.closest("li")).toHaveAttribute("data-action", "identity_revealed");
    expect(screen.getByText("Identity revealed")).toBeInTheDocument();
  });

  it("says when nothing has happened yet", async () => {
    vi.spyOn(api, "timeline").mockResolvedValue([] as never);
    render(<TimelineTab applicationId="7" />);
    expect(await screen.findByText("Nothing has happened yet")).toBeInTheDocument();
  });

  it("loads again when the page says something changed", async () => {
    const spy = vi.spyOn(api, "timeline").mockResolvedValue([] as never);
    const { rerender } = render(<TimelineTab applicationId="7" refreshKey={1} />);
    await screen.findByText("Nothing has happened yet");
    rerender(<TimelineTab applicationId="7" refreshKey={2} />);
    expect(spy).toHaveBeenCalledTimes(2);
  });

  it("shows an error and loads again at once on retry", async () => {
    const spy = vi.spyOn(api, "timeline").mockRejectedValueOnce(new Error("Boom"));
    const user = userEvent.setup();
    render(<TimelineTab applicationId="7" />);
    expect(await screen.findByText("Boom")).toBeInTheDocument();
    spy.mockResolvedValue([] as never);
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("Nothing has happened yet")).toBeInTheDocument();
  });
});
