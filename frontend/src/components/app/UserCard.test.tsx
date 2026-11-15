import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { UserCard } from "./UserCard";

function renderCard(props: Partial<React.ComponentProps<typeof UserCard>> = {}) {
  const onSignOut = vi.fn();
  render(
    <MemoryRouter>
      <UserCard name="Sara Khan" role="recruiter" onSignOut={onSignOut} {...props} />
    </MemoryRouter>
  );
  return onSignOut;
}

describe("UserCard", () => {
  it("shows the name and the role", () => {
    renderCard();
    expect(screen.getByText("Sara Khan")).toBeInTheDocument();
    expect(screen.getByText("recruiter")).toBeInTheDocument();
  });

  it("signs out with the button", async () => {
    const onSignOut = renderCard();
    await userEvent.setup().click(screen.getByRole("button", { name: "Sign out" }));
    expect(onSignOut).toHaveBeenCalledOnce();
  });

  it("links to the change password page", () => {
    renderCard();
    expect(screen.getByRole("link", { name: "Change password" })).toHaveAttribute("href", "/change-password");
  });

  it("keeps both actions, without the name, when collapsed", () => {
    renderCard({ collapsed: true });
    expect(screen.queryByText("Sara Khan")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Sign out" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Change password" })).toBeInTheDocument();
  });
});
