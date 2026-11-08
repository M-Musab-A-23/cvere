import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../../auth/AuthContext.jsx";
import AuthPage from "./AuthPage";
import { RequestAccessForm } from "./RequestAccessForm";
import { signInMessage } from "./SignInForm";
import { DEFAULT_ACCESS_EMAIL } from "./accessRequest";

function stubMedia(matches: Record<string, boolean>) {
  vi.stubGlobal("matchMedia", (query: string) => ({
    matches: Object.entries(matches).some(([key, value]) => query.includes(key) && value),
    media: query,
    addEventListener: () => {},
    removeEventListener: () => {},
  }));
}

function server(status = 401, body: unknown = { detail: "Not logged in" }) {
  vi.stubGlobal(
    "fetch",
    vi.fn(() =>
      Promise.resolve({
        ok: status < 400,
        status,
        text: () => Promise.resolve(JSON.stringify(body)),
      })
    )
  );
}

function Where() {
  return <p data-testid="where">{useLocation().pathname}</p>;
}

// The same element for both routes, as in App.jsx, so a switch must not remount the page.
const page = <AuthPage />;

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AuthProvider>
        <Where />
        <Routes>
          <Route path="/login" element={page} />
          <Route path="/register" element={page} />
        </Routes>
      </AuthProvider>
    </MemoryRouter>
  );
}

beforeEach(() => {
  // Reduced motion: the switch is instant, so the tests need no animation events.
  stubMedia({ "prefers-reduced-motion": true, "min-width": true });
  server();
});
afterEach(() => vi.unstubAllGlobals());

describe("the two states of AuthPage", () => {
  it("shows sign in at /login and leaves the request form inert and hidden from assistive technology", async () => {
    renderAt("/login");
    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Request access" })).not.toBeInTheDocument();
    const hidden = document.querySelector(".auth-form--request")!;
    expect(hidden).toHaveAttribute("inert");
    expect(hidden).toHaveAttribute("aria-hidden", "true");
    expect(document.querySelector(".auth-form--signin")).not.toHaveAttribute("inert");
  });

  it("shows request access at /register and hides the sign-in side", async () => {
    renderAt("/register");
    expect(await screen.findByRole("heading", { name: "Request access" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Sign in" })).not.toBeInTheDocument();
    expect(document.querySelector(".auth-form--signin")).toHaveAttribute("inert");
    expect(document.querySelector(".auth-form--request")).not.toHaveAttribute("inert");
  });

  it("switches both ways with the links, changes the URL, and keeps the page mounted", async () => {
    const user = userEvent.setup();
    renderAt("/login");
    const email = await screen.findByRole("textbox", { name: "Work email" });
    await user.type(email, "kept@company.com");

    await user.click(screen.getByRole("link", { name: "Request access" }));
    expect(screen.getByTestId("where")).toHaveTextContent("/register");
    expect(await screen.findByRole("heading", { name: "Request access" })).toBeInTheDocument();
    expect(document.querySelector(".auth-form--signin")).toHaveAttribute("inert");

    await user.click(screen.getByRole("link", { name: "Sign in" }));
    expect(screen.getByTestId("where")).toHaveTextContent("/login");
    // Same DOM node, same typed value: nothing was unmounted on the way.
    const again = await screen.findByRole("textbox", { name: "Work email" });
    expect(again).toBe(email);
    expect(again).toHaveValue("kept@company.com");
  });

  it("announces the change and moves focus to the first field of the new form", async () => {
    const user = userEvent.setup();
    renderAt("/login");
    await screen.findByRole("heading", { name: "Sign in" });
    expect(screen.getByRole("textbox", { name: "Work email" })).toHaveFocus();
    expect(screen.getAllByRole("status").some((el) => el.textContent === "Request access form")).toBe(false);

    await user.click(screen.getByRole("link", { name: "Request access" }));
    await waitFor(() => expect(screen.getByRole("textbox", { name: "Full name" })).toHaveFocus());
    expect(screen.getAllByRole("status").some((el) => el.textContent === "Request access form")).toBe(true);
  });

  it("the sign-in link on the request form keeps where the visitor was heading", async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={[{ pathname: "/login", state: { from: { pathname: "/recruiter/jobs" } } }]}>
        <AuthProvider>
          <Where />
          <Routes>
            <Route path="/login" element={page} />
            <Route path="/register" element={page} />
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    );
    await user.click(await screen.findByRole("link", { name: "Request access" }));
    await user.click(screen.getByRole("link", { name: "Sign in" }));
    expect(screen.getByTestId("where")).toHaveTextContent("/login");
  });

  it("on a narrow screen offers a segmented control that switches the same way", async () => {
    stubMedia({ "prefers-reduced-motion": false, "min-width": false });
    const user = userEvent.setup();
    renderAt("/login");
    const group = await screen.findByRole("radiogroup", { name: "Account access" });
    await user.click(within(group).getByRole("radio", { name: "Request access" }));
    expect(screen.getByTestId("where")).toHaveTextContent("/register");
    expect(await screen.findByRole("heading", { name: "Request access" })).toBeInTheDocument();
  });
});

describe("blade copy", () => {
  it("shows the copy for the state at rest and hides the other from assistive technology", async () => {
    renderAt("/register");
    await screen.findByRole("heading", { name: "Request access" });
    const signin = document.querySelector(".auth-copy--signin")!;
    const request = document.querySelector(".auth-copy--request")!;
    expect(request).toHaveAttribute("data-visible", "true");
    expect(request).toHaveTextContent("An admin sets up your account and role.");
    expect(signin).toHaveAttribute("data-visible", "false");
    expect(signin).toHaveAttribute("aria-hidden", "true");
  });
});

describe("password field", () => {
  it("has a labelled show and hide button", async () => {
    const user = userEvent.setup();
    renderAt("/login");
    const field = await screen.findByLabelText("Password");
    expect(field).toHaveAttribute("type", "password");
    expect(field).toHaveAttribute("autocomplete", "current-password");
    expect(screen.getByRole("textbox", { name: "Work email" })).toHaveAttribute("autocomplete", "username");
    await user.click(screen.getByRole("button", { name: "Show password" }));
    expect(field).toHaveAttribute("type", "text");
    expect(screen.getByRole("button", { name: "Hide password" })).toBeInTheDocument();
  });

  it("does not offer controls the backend cannot honour", async () => {
    renderAt("/login");
    await screen.findByRole("heading", { name: "Sign in" });
    expect(screen.queryByText(/keep me signed in/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/forgot password/i)).not.toBeInTheDocument();
    // Sign-in does not enforce a length, so it does not state one.
    expect(screen.queryByText(/at least 12 characters/i)).not.toBeInTheDocument();
  });
});

describe("sign-in errors", () => {
  it("shows inline errors without calling the server", async () => {
    const user = userEvent.setup();
    renderAt("/login");
    await user.click(await screen.findByRole("button", { name: "Sign in" }));
    expect(screen.getByText("Enter your work email.")).toBeInTheDocument();
    expect(screen.getByText("Enter your password.")).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Work email" })).toHaveFocus();
    // Only the "who am I" call at start-up: no login request.
    const calls = (fetch as unknown as { mock: { calls: unknown[][] } }).mock.calls;
    expect(calls.every((c) => String(c[0]).endsWith("/auth/me"))).toBe(true);
  });

  it("explains a network failure and a lockout in the server's words", () => {
    expect(signInMessage({ status: 0, message: "Could not reach the server. Check your connection and try again." })).toMatch(
      /Could not reach the server/
    );
    expect(signInMessage({ status: 429, message: "Too many failed attempts. Try again in a few minutes." })).toMatch(
      /Too many failed attempts/
    );
    expect(signInMessage({ status: 429 })).toMatch(/Too many failed attempts/);
    expect(signInMessage(undefined)).toBe("Could not sign in. Try again.");
  });
});

describe("RequestAccessForm", () => {
  function setup(openMail = vi.fn()) {
    render(
      <MemoryRouter>
        <RequestAccessForm openMail={openMail} />
      </MemoryRouter>
    );
    return { openMail, user: userEvent.setup() };
  }

  it("validates before opening anything", async () => {
    const { openMail, user } = setup();
    await user.click(screen.getByRole("button", { name: "Request access" }));
    expect(screen.getByText("Enter your full name.")).toBeInTheDocument();
    expect(screen.getByText("Enter your work email.")).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Full name" })).toHaveFocus();
    expect(openMail).not.toHaveBeenCalled();
  });

  it("opens the prepared email, confirms, and shows the address to copy", async () => {
    const { openMail, user } = setup();
    await user.type(screen.getByRole("textbox", { name: "Full name" }), "Sara Khan");
    await user.type(screen.getByRole("textbox", { name: "Work email" }), "sara@company.com");
    await user.click(screen.getByRole("button", { name: "Request access" }));

    expect(openMail).toHaveBeenCalledTimes(1);
    const href = openMail.mock.calls[0][0] as string;
    expect(href.startsWith(`mailto:${DEFAULT_ACCESS_EMAIL}?subject=CVere%20access%20request&body=`)).toBe(true);
    expect(decodeURIComponent(href)).toContain("Name: Sara Khan");
    expect(decodeURIComponent(href)).toContain("Email: sara@company.com");

    expect(
      screen.getByText("Your email app should open. An admin will create your account and send a one-time password.")
    ).toBeInTheDocument();
    expect(screen.getByTestId("access-address")).toHaveTextContent(DEFAULT_ACCESS_EMAIL);
    expect(screen.getByRole("link", { name: "Open the email app again" })).toHaveAttribute("href", href);
  });

  it("copies the address", async () => {
    const { user } = setup();
    await user.type(screen.getByRole("textbox", { name: "Full name" }), "Sara Khan");
    await user.type(screen.getByRole("textbox", { name: "Work email" }), "sara@company.com");
    await user.click(screen.getByRole("button", { name: "Request access" }));
    await user.click(screen.getByRole("button", { name: "Copy" }));
    expect(await screen.findByRole("button", { name: "Copied" })).toBeInTheDocument();
    // user-event gives the page a working clipboard; read back what was put on it.
    expect(await navigator.clipboard.readText()).toBe(DEFAULT_ACCESS_EMAIL);
  });

  it("has no password field and uses the right autocomplete values", () => {
    setup();
    expect(screen.getByRole("textbox", { name: "Full name" })).toHaveAttribute("autocomplete", "name");
    expect(screen.getByRole("textbox", { name: "Work email" })).toHaveAttribute("autocomplete", "email");
    expect(screen.queryByLabelText(/password/i)).not.toBeInTheDocument();
  });
});
