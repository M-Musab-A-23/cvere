import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../../api.js";
import * as auth from "../../auth/AuthContext.jsx";
import Users from "./Users.jsx";

const ME = { id: 1, email: "root@example.com", full_name: "Root Admin", role: "admin" };
const SARA = {
  id: 2,
  email: "sara@example.com",
  full_name: "Sara Khan",
  role: "recruiter",
  is_active: true,
  must_change_password: false,
  last_login_at: null,
};
const OFF = { ...SARA, id: 3, email: "omar@example.com", full_name: "Omar Ali", is_active: false };

function renderUsers() {
  return render(
    <MemoryRouter>
      <Users />
    </MemoryRouter>
  );
}

beforeEach(() => {
  vi.spyOn(auth, "useAuth").mockReturnValue({ user: ME });
  vi.spyOn(api, "users").mockResolvedValue([{ ...ME, is_active: true, must_change_password: false }, SARA, OFF]);
});
afterEach(() => vi.restoreAllMocks());

describe("Users", () => {
  it("lists the users with their role and status", async () => {
    renderUsers();
    const row = (await screen.findByText("Sara Khan")).closest("tr");
    expect(within(row).getByText("Active")).toBeInTheDocument();
    expect(within(row).getByLabelText("Role of Sara Khan")).toHaveValue("recruiter");
    expect(within(screen.getByText("Omar Ali").closest("tr")).getByText("Deactivated")).toBeInTheDocument();
  });

  it("creates a user and shows the one-time password once", async () => {
    vi.spyOn(api, "createUser").mockResolvedValue({
      ...SARA,
      id: 9,
      full_name: "New Person",
      email: "new@example.com",
      one_time_password: "Xy7-abc-123-qq",
    });
    const user = userEvent.setup();
    renderUsers();
    await screen.findByText("Sara Khan");
    await user.type(screen.getByLabelText(/Full name/), "New Person");
    await user.type(screen.getByLabelText(/^Email/), "new@example.com");
    await user.selectOptions(screen.getByLabelText("Role"), "interviewer");
    await user.click(screen.getByRole("button", { name: "Create user" }));

    expect(api.createUser).toHaveBeenCalledWith({
      full_name: "New Person",
      email: "new@example.com",
      role: "interviewer",
    });
    expect(await screen.findByTestId("one-time-password")).toHaveTextContent("Xy7-abc-123-qq");
    await user.click(screen.getByRole("button", { name: "I have copied it" }));
    expect(screen.queryByTestId("one-time-password")).not.toBeInTheDocument();
  });

  it("deactivates and reactivates", async () => {
    vi.spyOn(api, "deactivateUser").mockResolvedValue({});
    vi.spyOn(api, "reactivateUser").mockResolvedValue({});
    const user = userEvent.setup();
    renderUsers();
    const sara = (await screen.findByText("Sara Khan")).closest("tr");
    await user.click(within(sara).getByRole("button", { name: "Deactivate" }));
    await waitFor(() => expect(api.deactivateUser).toHaveBeenCalledWith(2));
    const omar = screen.getByText("Omar Ali").closest("tr");
    await user.click(within(omar).getByRole("button", { name: "Reactivate" }));
    await waitFor(() => expect(api.reactivateUser).toHaveBeenCalledWith(3));
  });

  it("will not let an admin deactivate themselves", async () => {
    renderUsers();
    const me = (await screen.findByText("Root Admin")).closest("tr");
    expect(within(me).getByRole("button", { name: "Deactivate" })).toBeDisabled();
  });

  it("changes a role and shows the server's refusal", async () => {
    vi.spyOn(api, "changeRole").mockRejectedValue(new Error("There must be at least one active admin"));
    const user = userEvent.setup();
    renderUsers();
    await screen.findByText("Sara Khan");
    await user.selectOptions(screen.getByLabelText("Role of Sara Khan"), "admin");
    expect(api.changeRole).toHaveBeenCalledWith(2, "admin");
    expect(await screen.findByRole("alert")).toHaveTextContent("at least one active admin");
  });

  it("resets a password and shows the new one once", async () => {
    vi.spyOn(api, "resetPassword").mockResolvedValue({ ...SARA, one_time_password: "reset-me-now-1" });
    const user = userEvent.setup();
    renderUsers();
    const sara = (await screen.findByText("Sara Khan")).closest("tr");
    await user.click(within(sara).getByRole("button", { name: "Reset password" }));
    expect(await screen.findByTestId("one-time-password")).toHaveTextContent("reset-me-now-1");
  });
});
