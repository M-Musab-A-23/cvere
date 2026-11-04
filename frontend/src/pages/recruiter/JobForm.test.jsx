import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import JobForm, { shortlistTargetProblem, toFormValues } from "./JobForm.jsx";

async function fillRequired(user) {
  await user.type(screen.getByLabelText(/^Title/), "Lecturer");
  await user.type(screen.getByLabelText(/^Description/), "Teach students.");
}

describe("JobForm shortlist target", () => {
  it("leaves the target out of the payload when it is blank", async () => {
    const onSubmit = vi.fn();
    const user = userEvent.setup();
    render(<JobForm submitLabel="Save draft" onSubmit={onSubmit} />);
    await fillRequired(user);
    await user.click(screen.getByRole("button", { name: "Save draft" }));
    expect(onSubmit).toHaveBeenCalledTimes(1);
    expect(onSubmit.mock.calls[0][0]).not.toHaveProperty("shortlist_target");
  });

  it("sends the target as a number", async () => {
    const onSubmit = vi.fn();
    const user = userEvent.setup();
    render(<JobForm submitLabel="Save draft" onSubmit={onSubmit} />);
    await fillRequired(user);
    await user.type(screen.getByLabelText(/^Shortlist target/), "8");
    await user.click(screen.getByRole("button", { name: "Save draft" }));
    expect(onSubmit.mock.calls[0][0].shortlist_target).toBe(8);
  });

  it.each(["0", "51", "2.5"])("refuses %s", async (value) => {
    const onSubmit = vi.fn();
    const user = userEvent.setup();
    render(<JobForm submitLabel="Save draft" onSubmit={onSubmit} />);
    await fillRequired(user);
    await user.type(screen.getByLabelText(/^Shortlist target/), value);
    await user.click(screen.getByRole("button", { name: "Save draft" }));
    expect(onSubmit).not.toHaveBeenCalled();
    expect(screen.getByText(/whole number from 1 to 50/i)).toBeInTheDocument();
  });

  it("shows the saved target when editing", () => {
    render(<JobForm job={{ title: "T", description: "D", shortlist_target: 12 }} submitLabel="Save" onSubmit={() => {}} />);
    expect(screen.getByLabelText(/^Shortlist target/)).toHaveValue(12);
  });

  it("validates the range in one place", () => {
    expect(shortlistTargetProblem("")).toBeNull();
    expect(shortlistTargetProblem("1")).toBeNull();
    expect(shortlistTargetProblem("50")).toBeNull();
    expect(shortlistTargetProblem("0")).not.toBeNull();
    expect(toFormValues({ shortlist_target: 3 }).shortlist_target).toBe("3");
  });
});
