import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../../api.js";
import Fairness from "./Fairness.jsx";

const LABELS = { woman: "Woman", man: "Man", non_binary: "Non-binary", self_describe: "Self-described", yes: "Yes", no: "No" };

function shown(group, considered, selected, extra = {}) {
  return {
    group,
    suppressed: false,
    reason: null,
    considered,
    selected,
    rate: selected / considered,
    impact_ratio: 1,
    highest: false,
    outside_band: false,
    p_value: 0.5,
    significant: false,
    mean_fit: 60,
    fit_count: considered,
    mean_interview_level: null,
    interview_count: 0,
    ...extra,
  };
}

const hidden = (group) => ({ group, suppressed: true, reason: "insufficient sample" });

const GENDER = {
  attribute: "gender",
  label: "Gender",
  status: "ok",
  groups: [
    shown("woman", 25, 5, { impact_ratio: 0.33, outside_band: true, p_value: 0.004, significant: true, mean_fit: 58.2 }),
    shown("man", 25, 15, { highest: true, mean_fit: 59.1 }),
    hidden("non_binary"),
    hidden("self_describe"),
  ],
  prefer_not: { count: 12, suppressed: false, reason: null },
  flags: [{ group: "woman", impact_ratio: 0.33, p_value: 0.004, significant: true }],
  bands: {
    verdict: "persists_within_bands",
    without_fit: 0,
    bands: [
      { band: "0-40", status: "not enough data to compare", groups: [hidden("woman"), hidden("man"), hidden("non_binary"), hidden("self_describe")], flags: [] },
      {
        band: "40-65",
        status: "ok",
        groups: [shown("woman", 20, 4, { impact_ratio: 0.31, outside_band: true }), shown("man", 20, 13, { highest: true }), hidden("non_binary"), hidden("self_describe")],
        flags: [{ group: "woman" }],
      },
      { band: "65-100", status: "not enough data to compare", groups: [hidden("woman"), hidden("man"), hidden("non_binary"), hidden("self_describe")], flags: [] },
    ],
  },
};

const DISABILITY = {
  attribute: "disability",
  label: "Disability",
  status: "not enough data to compare",
  groups: [hidden("yes"), shown("no", 40, 18, { impact_ratio: null, p_value: null })],
  prefer_not: { count: null, suppressed: true, reason: "insufficient sample" },
  flags: [],
  bands: { verdict: "no_gap", without_fit: 0, bands: [] },
};

function report() {
  const step = (key, label, attributes) => ({ key, label, considered: 62, pending: 3, attributes });
  return {
    job: { id: 7, title: "Demo job", status: "open" },
    generated_at: "2026-11-05T10:00:00",
    applicants: 65,
    respondents: 52,
    response_rate: 0.8,
    group_labels: LABELS,
    transitions: [
      step("applied_shortlisted", "Applied, then shortlisted", [GENDER, DISABILITY]),
      step("shortlisted_interviewed", "Shortlisted, then invited to interview", [{ ...DISABILITY, bands: undefined }]),
    ],
    flags: [
      {
        transition: "applied_shortlisted",
        transition_label: "Applied, then shortlisted",
        attribute: "gender",
        attribute_label: "Gender",
        group: "woman",
        impact_ratio: 0.33,
        p_value: 0.004,
        significant: true,
        band_verdict: "persists_within_bands",
      },
    ],
    flag_count: 1,
  };
}

function renderPage(path = "/recruiter/fairness") {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Fairness />
    </MemoryRouter>
  );
}

afterEach(() => vi.restoreAllMocks());

function mockApi() {
  vi.spyOn(api, "fairnessSummary").mockResolvedValue([
    { job_id: 3, title: "Quiet job", status: "open", applicants: 20, response_rate: 0.5, flag_count: 0, flagged_attributes: [] },
    { job_id: 7, title: "Demo job", status: "open", applicants: 65, response_rate: 0.8, flag_count: 1, flagged_attributes: ["Gender"] },
  ]);
  return vi.spyOn(api, "fairnessReport").mockResolvedValue(report());
}

describe("the fairness page", () => {
  it("opens the first job with flags and shows the response rate and the flags", async () => {
    const load = mockApi();
    renderPage();
    expect(await screen.findByText("80%")).toBeInTheDocument();
    expect(load).toHaveBeenCalledWith(7);
    expect(screen.getByLabelText("Job")).toHaveValue("7");
    expect(screen.getByRole("option", { name: "Demo job (1 flag)" })).toBeInTheDocument();
    const flags = screen.getByText("1 flag for this job").closest(".alert");
    expect(within(flags).getByText(/persists within fit bands/)).toBeInTheDocument();
  });

  it("shows a table per question with the rates, the impact ratio band marker and the p-value", async () => {
    mockApi();
    renderPage("/recruiter/fairness?job=7");
    const gender = await screen.findByRole("region", { name: "Gender" });
    const woman = within(gender).getAllByRole("row").find((r) => r.textContent.startsWith("Woman"));
    expect(woman).toHaveClass("row--flagged");
    expect(within(woman).getByText("Flag")).toBeInTheDocument();
    expect(within(woman).getByText("20%")).toBeInTheDocument();
    expect(within(woman).getByRole("img", { name: /Impact ratio 0.33, outside the 0.8 to 1.25 band/ })).toBeInTheDocument();
    expect(within(woman).getByText("0.004")).toBeInTheDocument();
    expect(within(woman).getByText("p < 0.05")).toBeInTheDocument();
    expect(within(woman).getByText("58.2")).toBeInTheDocument();
    const man = within(gender).getAllByRole("row").find((r) => r.textContent.startsWith("Man"));
    expect(within(man).getByRole("img", { name: /inside the 0.8 to 1.25 band/ })).toBeInTheDocument();
    expect(man).not.toHaveClass("row--flagged");
    expect(within(gender).getByText(/Prefer not to say:/)).toHaveTextContent("12");
  });

  it("greys out suppressed groups with the reason and shows no numbers for them", async () => {
    mockApi();
    renderPage("/recruiter/fairness?job=7");
    const gender = await screen.findByRole("region", { name: "Gender" });
    const small = within(gender).getAllByRole("row").find((r) => r.textContent.startsWith("Non-binary"));
    expect(small).toHaveClass("row--suppressed");
    expect(small).toHaveTextContent("Insufficient sample (fewer than 10 people)");
    expect(small.querySelectorAll("td")).toHaveLength(1);
    const disability = screen.getByRole("region", { name: "Disability" });
    expect(within(disability).getByText(/Not enough data to compare/)).toBeInTheDocument();
    expect(within(disability).getByText(/Prefer not to say:/)).toHaveTextContent("fewer than 10");
  });

  it("shows the band table with the verdict at shortlisting", async () => {
    mockApi();
    renderPage("/recruiter/fairness?job=7");
    const gender = await screen.findByRole("region", { name: "Gender" });
    const bands = within(gender).getByLabelText("Within fit bands");
    expect(within(bands).getByText(/between candidates of similar fit/)).toBeInTheDocument();
    const headers = within(bands).getAllByRole("columnheader").map((h) => h.textContent);
    expect(headers).toEqual(["Group", "Fit 0-40", "Fit 40-65", "Fit 65-100"]);
    const woman = within(bands).getAllByRole("row").find((r) => r.textContent.startsWith("Woman"));
    const cells = within(woman).getAllByRole("cell");
    expect(cells[0]).toHaveClass("cell--suppressed");
    expect(cells[1]).toHaveClass("cell--flagged");
    expect(cells[1]).toHaveTextContent("4 of 20");
  });

  it("switches step, and the later steps have no band table", async () => {
    mockApi();
    renderPage("/recruiter/fairness?job=7");
    await screen.findByRole("region", { name: "Gender" });
    await userEvent.selectOptions(screen.getByLabelText("Step"), "shortlisted_interviewed");
    await waitFor(() => expect(screen.queryByRole("region", { name: "Gender" })).not.toBeInTheDocument());
    expect(screen.getByRole("region", { name: "Disability" })).toBeInTheDocument();
    expect(screen.queryByLabelText("Within fit bands")).not.toBeInTheDocument();
  });

  it("explains how to read it, including that a flag is not proof", async () => {
    mockApi();
    renderPage("/recruiter/fairness?job=7");
    await screen.findByRole("region", { name: "Gender" });
    expect(screen.getByText(/A flag is a prompt to look closer, not proof of bias/)).toBeInTheDocument();
    expect(screen.getByText(/fewer than 10 people are never shown or compared/)).toBeInTheDocument();
  });

  it("says when there is nothing yet", async () => {
    vi.spyOn(api, "fairnessSummary").mockResolvedValue([]);
    renderPage();
    expect(await screen.findByText("No applications yet")).toBeInTheDocument();
  });
});
