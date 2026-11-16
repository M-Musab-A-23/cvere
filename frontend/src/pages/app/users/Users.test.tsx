import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../../../api.js";
import { renderPage, signInAs } from "../testing";
import Users from "./Users";

const USERS = [
  { id: 1, full_name: "Ada Admin", email: "ada@example.com", role: "admin", is_active: true, must_change_password: false, last_login_at: "2026-11-15T09:00:00" },
  { id: 2, full_name: "Rae Recruiter", email: "rae@example.com", role: "recruiter", is_active: true, must_change_password: true, last_login_at: null },
  { id: 3, full_name: "Ira Interviewer", email: "ira@example.com", role: "interviewer", is_active: false, must_change_password: false, last_login_at: null },
];

const show = () => renderPage(<Users />, { path: "/app/users" });
const rowOf = (name: string) => screen.getByRole("cell", { name: new RegExp(`^${name}`) }).closest("tr") as HTMLElement;

beforeEach(() => signInAs("admin", { id: 1 }));
afterEach(() => vi.restoreAllMocks());

describe("Users", () => {
  it("shows a skeleton while loading", () => {
    vi.spyOn(api, "users").mockReturnValue(new Promise(() => undefined));
    show();
    expect(screen.getByRole("status", { name: "Loading users" })).toBeInTheDocument();
  });

  it("shows an error and loads again at once on retry", async () => {
    const spy = vi.spyOn(api, "users").mockRejectedValueOnce(new Error("Admins only"));
    const user = userEvent.setup();
    show();
    expect(await screen.findByText("Admins only")).toBeInTheDocument();
    spy.mockReturnValue(new Promise(() => undefined));
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(screen.getByRole("status", { name: "Loading users" })).toBeInTheDocument();
  });

  it("lists the users with their role badge, status and last sign-in", async () => {
    vi.spyOn(api, "users").mockResolvedValue(USERS as never);
    show();
    await screen.findByRole("table", { name: "Users" });
    expect(within(rowOf("Rae Recruiter")).getByText("Password not changed")).toBeInTheDocument();
    expect(within(rowOf("Rae Recruiter")).getByText("Never")).toBeInTheDocument();
    expect(within(rowOf("Ira Interviewer")).getByText("Deactivated")).toBeInTheDocument();
    expect(within(rowOf("Ada Admin")).getByLabelText("Role of Ada Admin")).toHaveValue("admin");
  });

  it("checks the new user's fields before sending", async () => {
    vi.spyOn(api, "users").mockResolvedValue(USERS as never);
    const create = vi.spyOn(api, "createUser");
    const user = userEvent.setup();
    show();
    await screen.findByRole("table", { name: "Users" });
    await user.click(screen.getByRole("button", { name: "Create user" }));
    expect(create).not.toHaveBeenCalled();
    expect(screen.getByText("Enter the person's full name.")).toBeInTheDocument();
    expect(screen.getByLabelText("Full name")).toHaveFocus();
  });

  it("creates a user and shows the one-time password once, with a copy button", async () => {
    vi.spyOn(api, "users").mockResolvedValue(USERS as never);
    vi.spyOn(api, "createUser").mockResolvedValue({ full_name: "Pat New", email: "pat@example.com", one_time_password: "x7-Kq-29" } as never);
    const user = userEvent.setup();
    show();
    await screen.findByRole("table", { name: "Users" });
    await user.type(screen.getByLabelText("Full name"), "Pat New");
    await user.type(screen.getByLabelText("Email"), "pat@example.com");
    await user.selectOptions(screen.getByLabelText("Role"), "interviewer");
    await user.click(screen.getByRole("button", { name: "Create user" }));
    await waitFor(() => expect(api.createUser).toHaveBeenCalledWith({ full_name: "Pat New", email: "pat@example.com", role: "interviewer" }));
    expect(await screen.findByTestId("one-time-password")).toHaveTextContent("x7-Kq-29");
    expect(screen.getByText(/it will not be shown again/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Copy password" }));
    expect(await navigator.clipboard.readText()).toBe("x7-Kq-29");
    await user.click(screen.getByRole("button", { name: "I have copied it" }));
    expect(screen.queryByTestId("one-time-password")).not.toBeInTheDocument();
  });

  it("deactivates and reactivates only after a confirmation", async () => {
    vi.spyOn(api, "users").mockResolvedValue(USERS as never);
    vi.spyOn(api, "deactivateUser").mockResolvedValue({} as never);
    vi.spyOn(api, "reactivateUser").mockResolvedValue({} as never);
    const user = userEvent.setup();
    show();
    await screen.findByRole("table", { name: "Users" });
    await user.click(screen.getByRole("button", { name: "Deactivate Rae Recruiter" }));
    expect(api.deactivateUser).not.toHaveBeenCalled();
    await user.click(within(screen.getByRole("dialog", { name: "Deactivate this account" })).getByRole("button", { name: "Deactivate" }));
    await waitFor(() => expect(api.deactivateUser).toHaveBeenCalledWith(2));
    await user.click(screen.getByRole("button", { name: "Reactivate Ira Interviewer" }));
    await user.click(within(screen.getByRole("dialog", { name: "Reactivate this account" })).getByRole("button", { name: "Reactivate" }));
    await waitFor(() => expect(api.reactivateUser).toHaveBeenCalledWith(3));
  });

  it("will not let an admin deactivate themselves", async () => {
    vi.spyOn(api, "users").mockResolvedValue(USERS as never);
    show();
    expect(await screen.findByRole("button", { name: "Deactivate Ada Admin" })).toBeDisabled();
  });

  it("resets a password after a confirmation and shows the new one once", async () => {
    vi.spyOn(api, "users").mockResolvedValue(USERS as never);
    vi.spyOn(api, "resetPassword").mockResolvedValue({ full_name: "Rae Recruiter", email: "rae@example.com", one_time_password: "new-pass-1" } as never);
    const user = userEvent.setup();
    show();
    await user.click(await screen.findByRole("button", { name: "Reset the password of Rae Recruiter" }));
    expect(api.resetPassword).not.toHaveBeenCalled();
    await user.click(within(screen.getByRole("dialog", { name: "Reset this password" })).getByRole("button", { name: "Reset password" }));
    expect(await screen.findByTestId("one-time-password")).toHaveTextContent("new-pass-1");
  });

  it("changes a role and shows the server's refusal", async () => {
    vi.spyOn(api, "users").mockResolvedValue(USERS as never);
    vi.spyOn(api, "changeRole").mockRejectedValue(new Error("The last admin cannot lose the role"));
    const user = userEvent.setup();
    show();
    await user.selectOptions(await screen.findByLabelText("Role of Ada Admin"), "recruiter");
    expect(await screen.findByRole("alert")).toHaveTextContent("The last admin cannot lose the role");
  });
});
