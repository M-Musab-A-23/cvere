import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../../api.js";
import * as auth from "../../auth/AuthContext.jsx";
import { renderPage } from "../app/testing";
import ChangePasswordPage from "./ChangePasswordPage";

function signIn(mustChange: boolean) {
  const refresh = vi.fn().mockResolvedValue(undefined);
  vi.spyOn(auth, "useAuth").mockReturnValue({
    user: { id: 1, email: "rae@example.com", full_name: "Rae", role: "recruiter", is_active: true, must_change_password: mustChange },
    loading: false,
    expired: false,
    login: vi.fn(),
    logout: vi.fn(),
    refresh,
  } as ReturnType<typeof auth.useAuth>);
  return refresh;
}

const show = () => renderPage(<ChangePasswordPage />, { path: "/change-password" });

afterEach(() => vi.restoreAllMocks());

describe("ChangePasswordPage", () => {
  it("asks for a new password after the first sign-in", () => {
    signIn(true);
    show();
    expect(screen.getByRole("heading", { level: 1, name: "Change your password" })).toBeInTheDocument();
    expect(screen.getByText("Choose your own password")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Sign out" })).toBeInTheDocument();
  });

  it("explains a password that is too short or not repeated", async () => {
    signIn(false);
    const user = userEvent.setup();
    show();
    await user.type(screen.getByLabelText("New password"), "short");
    expect(screen.getByText("Use at least 10 characters (5 so far).")).toBeInTheDocument();
    await user.type(screen.getByLabelText("Repeat the new password"), "other");
    expect(screen.getByText("The two new passwords are not the same.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Change password" })).toBeDisabled();
  });

  it("changes the password and says so", async () => {
    const refresh = signIn(false);
    vi.spyOn(api, "changePassword").mockResolvedValue({} as never);
    const user = userEvent.setup();
    show();
    await user.type(screen.getByLabelText("Current password"), "old-password-1");
    await user.type(screen.getByLabelText("New password"), "new-password-22");
    await user.type(screen.getByLabelText("Repeat the new password"), "new-password-22");
    await user.click(screen.getByRole("button", { name: "Change password" }));
    await waitFor(() => expect(api.changePassword).toHaveBeenCalledWith("old-password-1", "new-password-22"));
    expect(refresh).toHaveBeenCalled();
    expect(await screen.findByText("Password changed")).toBeInTheDocument();
  });

  it("shows the server's refusal", async () => {
    signIn(false);
    vi.spyOn(api, "changePassword").mockRejectedValue(new Error("The current password is wrong"));
    const user = userEvent.setup();
    show();
    await user.type(screen.getByLabelText("Current password"), "wrong-password");
    await user.type(screen.getByLabelText("New password"), "new-password-22");
    await user.type(screen.getByLabelText("Repeat the new password"), "new-password-22");
    await user.click(screen.getByRole("button", { name: "Change password" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("The current password is wrong");
  });
});
