import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../../api.js";
import SelfIdCard from "./SelfIdCard.jsx";

const ANSWERS = { gender: "woman", age_band: "25_34", disability: "no", first_generation_graduate: "yes" };

function view(extra = {}) {
  return { answers: null, submitted_at: null, editable: true, options: {}, ...extra };
}

async function card() {
  return screen.findByRole("region", { name: "Help us check our process is fair" });
}

afterEach(() => vi.restoreAllMocks());

describe("the self-identification section", () => {
  it("explains in plain words that it is optional, unseen by recruiters and reported only in groups of 10", async () => {
    vi.spyOn(api, "demographics").mockResolvedValue(view());
    render(<SelfIdCard token="tok" />);
    const section = await card();
    expect(within(section).getByText(/These questions are optional/)).toBeInTheDocument();
    expect(within(section).getByText(/Recruiters and interviewers never see your answers/)).toBeInTheDocument();
    expect(within(section).getByText(/never used to score or rank anyone/)).toBeInTheDocument();
    expect(within(section).getByText(/fewer than 10 people is left out/)).toBeInTheDocument();
  });

  it("starts every question at Prefer not to say", async () => {
    vi.spyOn(api, "demographics").mockResolvedValue(view());
    render(<SelfIdCard token="tok" />);
    const section = await card();
    const selects = within(section).getAllByRole("combobox");
    expect(selects).toHaveLength(4);
    selects.forEach((s) => expect(s).toHaveValue("prefer_not"));
    expect(within(section).queryByRole("button", { name: "Remove my answers" })).not.toBeInTheDocument();
  });

  it("saves the chosen answers, and only the choices", async () => {
    vi.spyOn(api, "demographics").mockResolvedValue(view());
    const save = vi
      .spyOn(api, "saveDemographics")
      .mockResolvedValue(view({ answers: { ...ANSWERS, gender: "self_describe" }, submitted_at: "2026-11-05T10:00:00" }));
    render(<SelfIdCard token="tok" />);
    const section = await card();
    await userEvent.selectOptions(within(section).getByLabelText("Gender"), "self_describe");
    await userEvent.click(within(section).getByRole("button", { name: "Save my answers" }));
    expect(save).toHaveBeenCalledWith("tok", {
      gender: "self_describe",
      age_band: "prefer_not",
      disability: "prefer_not",
      first_generation_graduate: "prefer_not",
    });
    expect(await within(section).findByText(/Your answers are saved/)).toBeInTheDocument();
    expect(within(section).getByRole("button", { name: "Update my answers" })).toBeInTheDocument();
    expect(within(section).queryByRole("textbox")).not.toBeInTheDocument();
  });

  it("removes the answers", async () => {
    vi.spyOn(api, "demographics").mockResolvedValue(view({ answers: ANSWERS, submitted_at: "2026-11-05T10:00:00" }));
    const remove = vi.spyOn(api, "deleteDemographics").mockResolvedValue(view());
    render(<SelfIdCard token="tok" />);
    const section = await card();
    expect(within(section).getByLabelText("Gender")).toHaveValue("woman");
    await userEvent.click(within(section).getByRole("button", { name: "Remove my answers" }));
    expect(remove).toHaveBeenCalledWith("tok");
    await waitFor(() => expect(within(section).getByLabelText("Gender")).toHaveValue("prefer_not"));
    expect(within(section).getByText(/Your answers have been removed/)).toBeInTheDocument();
  });

  it("after a final decision shows the answers locked, with removal still possible", async () => {
    vi.spyOn(api, "demographics").mockResolvedValue(
      view({ answers: ANSWERS, submitted_at: "2026-11-05T10:00:00", editable: false })
    );
    render(<SelfIdCard token="tok" />);
    const section = await card();
    within(section).getAllByRole("combobox").forEach((s) => expect(s).toBeDisabled());
    expect(within(section).queryByRole("button", { name: /my answers/ })).toHaveTextContent("Remove my answers");
    expect(within(section).getByText(/can no longer be changed/)).toBeInTheDocument();
  });

  it("shows the server's message when saving fails", async () => {
    vi.spyOn(api, "demographics").mockResolvedValue(view());
    vi.spyOn(api, "saveDemographics").mockRejectedValue(new Error("The answers can no longer be changed"));
    render(<SelfIdCard token="tok" />);
    const section = await card();
    await userEvent.click(within(section).getByRole("button", { name: "Save my answers" }));
    expect(await within(section).findByRole("alert")).toHaveTextContent("can no longer be changed");
  });

  it("stays out of the way if the answers cannot be loaded", async () => {
    vi.spyOn(api, "demographics").mockRejectedValue(new Error("offline"));
    const { container } = render(<SelfIdCard token="tok" />);
    await waitFor(() => expect(api.demographics).toHaveBeenCalled());
    expect(container).toBeEmptyDOMElement();
  });
});
