import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../../../api.js";
import { renderPage, signInAs } from "../testing";
import { JobForm } from "./JobForm";
import { firstInvalid, shortlistTargetProblem, toPayload, toFormValues, validateJob } from "./jobFields";
import NewJob from "./NewJob";

afterEach(() => vi.restoreAllMocks());

describe("job form rules", () => {
  it("needs a title and a description, and a target in range when one is given", () => {
    const errors = validateJob({ ...toFormValues(), shortlist_target: "60" });
    expect(errors).toEqual({
      title: "Enter a job title.",
      description: "Enter a job description.",
      shortlist_target: "Enter a whole number from 1 to 50.",
    });
    expect(firstInvalid(errors)).toBe("title");
    expect(firstInvalid({ description: "x" })).toBe("description");
  });

  it("validates the range in one place", () => {
    expect(shortlistTargetProblem("")).toBeNull();
    expect(shortlistTargetProblem("5")).toBeNull();
    expect(shortlistTargetProblem("0")).toMatch(/1 to 50/);
    expect(shortlistTargetProblem("2.5")).toMatch(/1 to 50/);
  });

  it("leaves a blank target out of the payload and sends one as a number", () => {
    const base = { ...toFormValues(), title: " Lecturer ", description: "Teach." };
    expect(toPayload(base)).not.toHaveProperty("shortlist_target");
    expect(toPayload({ ...base, shortlist_target: "3" }).shortlist_target).toBe(3);
    expect(toPayload(base).title).toBe("Lecturer");
    expect(toPayload(base).department).toBeNull();
  });

  it("shows the saved target when editing", () => {
    expect(toFormValues({ shortlist_target: 7 }).shortlist_target).toBe("7");
  });
});

describe("JobForm", () => {
  it("shows every missing field and focuses the first", async () => {
    const onSubmit = vi.fn();
    const user = userEvent.setup();
    render(<JobForm submitLabel="Save draft" onSubmit={onSubmit} />);
    await user.click(screen.getByRole("button", { name: "Save draft" }));
    expect(onSubmit).not.toHaveBeenCalled();
    expect(screen.getByText("Enter a job title.")).toBeInTheDocument();
    expect(screen.getByText("Enter a job description.")).toBeInTheDocument();
    expect(screen.getByLabelText("Title")).toHaveFocus();
    expect(screen.getByLabelText("Title")).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByLabelText("Title")).toHaveAttribute("aria-describedby");
  });

  it("focuses the description when only it is missing", async () => {
    const user = userEvent.setup();
    render(<JobForm submitLabel="Save draft" onSubmit={vi.fn()} />);
    await user.type(screen.getByLabelText("Title"), "Lecturer");
    await user.click(screen.getByRole("button", { name: "Save draft" }));
    expect(screen.getByLabelText("Description")).toHaveFocus();
  });

  it("sends the payload once the fields are valid", async () => {
    const onSubmit = vi.fn().mockResolvedValue(undefined);
    const user = userEvent.setup();
    render(<JobForm submitLabel="Save draft" onSubmit={onSubmit} />);
    await user.type(screen.getByLabelText("Title"), "Lecturer");
    await user.type(screen.getByLabelText("Description"), "Teach.");
    await user.type(screen.getByLabelText("Shortlist target"), "4");
    await user.selectOptions(screen.getByLabelText("Employment type"), "contract");
    await user.click(screen.getByRole("button", { name: "Save draft" }));
    await waitFor(() => expect(onSubmit).toHaveBeenCalled());
    expect(onSubmit.mock.calls[0][0]).toMatchObject({ title: "Lecturer", description: "Teach.", shortlist_target: 4, employment_type: "contract" });
  });
});

describe("NewJob", () => {
  it("saves a draft and opens the job", async () => {
    signInAs("recruiter");
    vi.spyOn(api, "createJob").mockResolvedValue({ id: 9 } as never);
    const user = userEvent.setup();
    renderPage(<NewJob />, { path: "/app/jobs/new" });
    expect(screen.getByRole("heading", { level: 1, name: "New job" })).toBeInTheDocument();
    await user.type(screen.getByLabelText("Title"), "Lecturer");
    await user.type(screen.getByLabelText("Description"), "Teach.");
    await user.click(screen.getByRole("button", { name: "Save draft" }));
    await waitFor(() => expect(screen.getByTestId("where")).toHaveTextContent("/app/jobs/9"));
  });

  it("explains that publishing waits for an approved rubric", () => {
    signInAs("recruiter");
    renderPage(<NewJob />, { path: "/app/jobs/new" });
    expect(screen.getByText("Publishing comes after the rubric")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Publish" })).not.toBeInTheDocument();
  });

  it("shows the server's refusal", async () => {
    signInAs("recruiter");
    vi.spyOn(api, "createJob").mockRejectedValue(new Error("Title too long"));
    const user = userEvent.setup();
    renderPage(<NewJob />, { path: "/app/jobs/new" });
    await user.type(screen.getByLabelText("Title"), "Lecturer");
    await user.type(screen.getByLabelText("Description"), "Teach.");
    await user.click(screen.getByRole("button", { name: "Save draft" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Title too long");
  });
});
