import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App.jsx";
import { api, csrfToken, setAuthHandlers } from "../api.js";
import { loaders } from "../staffPages.js";
import { AuthProvider, homeFor } from "./AuthContext.jsx";

const RECRUITER = {
  id: 2,
  email: "sara@example.com",
  full_name: "Sara Khan",
  role: "recruiter",
  is_active: true,
  must_change_password: false,
};

function reply(status, body) {
  return Promise.resolve({
    ok: status >= 200 && status < 300,
    status,
    text: () => Promise.resolve(body === undefined ? "" : JSON.stringify(body)),
  });
}

const res = (status, body) => ({ __status: status, body });

// Routes the fake server knows: "METHOD /path" -> a function returning res(status, body), or a value.
function fakeServer(routes) {
  const calls = [];
  vi.stubGlobal(
    "fetch",
    vi.fn((url, init = {}) => {
      const method = init.method ?? "GET";
      calls.push({ url, method, headers: init.headers ?? {}, body: init.body });
      const handler = routes[`${method} ${url}`];
      if (handler === undefined) return reply(404, { detail: `no route ${method} ${url}` });
      const result = typeof handler === "function" ? handler(init) : handler;
      return result && result.__status ? reply(result.__status, result.body) : reply(200, result);
    })
  );
  return calls;
}

// The staff pages are lazy chunks. Load them once before the tests, so a test that lands on one
// waits for the page itself rather than for the first transform of its module, which can take
// longer than a query's limit when the whole suite runs at once.
beforeAll(() => Promise.all(Object.values(loaders).map((load) => load())), 120_000);

function renderAt(path) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AuthProvider>
        <App />
      </AuthProvider>
    </MemoryRouter>
  );
}

// The login cookie pair that a signed-in browser holds. The app only asks who is signed in when
// the readable one is there.
function signedIn() {
  document.cookie = "cvere_csrf=test-token";
}

beforeEach(() => {
  document.cookie = "cvere_csrf=; expires=Thu, 01 Jan 1970 00:00:00 GMT";
});
afterEach(() => {
  vi.unstubAllGlobals();
  setAuthHandlers({});
});

describe("login and redirects", () => {
  it("sends a visitor to /login and back to the page they wanted after signing in", async () => {
    let loggedIn = false;
    fakeServer({
      "GET /api/auth/me": () => (loggedIn ? RECRUITER : res(401, { detail: "Not logged in" })),
      "POST /api/auth/login": () => {
        loggedIn = true;
        return RECRUITER;
      },
      "GET /api/jobs": [],
    });
    const user = userEvent.setup();
    renderAt("/app/jobs");

    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
    await user.type(screen.getByRole("textbox", { name: "Work email" }), "sara@example.com");
    await user.type(screen.getByLabelText("Password"), "correct horse battery");
    await user.click(screen.getByRole("button", { name: "Sign in" }));

    expect(await screen.findByRole("heading", { name: "Jobs" })).toBeInTheDocument();
    expect(screen.getAllByText("Sara Khan").length).toBeGreaterThan(0);
  });

  it("shows the server's message for a wrong password and stays on the form", async () => {
    fakeServer({
      "GET /api/auth/me": res(401, { detail: "Not logged in" }),
      "POST /api/auth/login": res(401, { detail: "Incorrect email or password" }),
    });
    const user = userEvent.setup();
    renderAt("/login");
    await user.type(await screen.findByRole("textbox", { name: "Work email" }), "sara@example.com");
    await user.type(screen.getByLabelText("Password"), "nope");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Incorrect email or password");
    expect(screen.getByRole("button", { name: "Sign in" })).toBeInTheDocument();
  });

  it("shows the too-many-attempts message from a 429", async () => {
    fakeServer({
      "GET /api/auth/me": res(401, { detail: "Not logged in" }),
      "POST /api/auth/login": res(429, { detail: "Too many failed attempts. Try again in a few minutes." }),
    });
    const user = userEvent.setup();
    renderAt("/login");
    await user.type(await screen.findByRole("textbox", { name: "Work email" }), "sara@example.com");
    await user.type(screen.getByLabelText("Password"), "x");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Too many failed attempts");
  });

  it("does not ask the server who is signed in when there is no login cookie", async () => {
    const calls = fakeServer({ "GET /api/jobs": [] });
    renderAt("/careers");
    await screen.findByRole("heading", { level: 1 });
    expect(calls.some((c) => c.url === "/api/auth/me")).toBe(false);
  });

  it("asks once when the login cookie is there, and a rejected session still ends the login", async () => {
    signedIn();
    const calls = fakeServer({ "GET /api/auth/me": res(401, { detail: "Not logged in" }), "GET /api/jobs": [] });
    renderAt("/app/jobs");
    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
    expect(calls.filter((c) => c.url === "/api/auth/me")).toHaveLength(1);
  });

  it("keeps the careers pages public", async () => {
    fakeServer({
      "GET /api/auth/me": res(401, { detail: "Not logged in" }),
      "GET /api/public/jobs": [],
    });
    renderAt("/careers");
    expect(await screen.findByRole("heading", { name: /Open positions|Careers/i })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Sign in" })).not.toBeInTheDocument();
  });

  it("a user who must change the password is sent to that page first", async () => {
    signedIn();
    fakeServer({
      "GET /api/auth/me": { ...RECRUITER, must_change_password: true },
    });
    renderAt("/app/jobs");
    expect(await screen.findByRole("heading", { name: "Change your password" })).toBeInTheDocument();
  });

  it("an interviewer has no dashboard: /app goes to the jobs", async () => {
    signedIn();
    fakeServer({
      "GET /api/auth/me": { ...RECRUITER, role: "interviewer" },
      "GET /api/jobs": [],
    });
    renderAt("/app");
    expect(await screen.findByRole("heading", { name: "Jobs" })).toBeInTheDocument();
  });

  it("only an admin has the fairness monitor in the sidebar and can open it", async () => {
    signedIn();
    fakeServer({ "GET /api/auth/me": { ...RECRUITER, role: "admin" }, "GET /api/jobs": [] });
    const { unmount } = renderAt("/app/jobs");
    const nav = await screen.findByRole("navigation", { name: "Workspace" });
    expect(within(nav).getByRole("link", { name: "Fairness" })).toHaveAttribute("href", "/app/fairness");
    unmount();
    vi.unstubAllGlobals();
    fakeServer({ "GET /api/auth/me": RECRUITER, "GET /api/jobs": [] });
    renderAt("/app/fairness");
    expect(await screen.findByText("You do not have access to this page")).toBeInTheDocument();
    expect(within(screen.getByRole("navigation", { name: "Workspace" })).queryByRole("link", { name: "Fairness" })).toBeNull();
  });

  it("an old /recruiter link still opens the page under /app, with the same role check", async () => {
    signedIn();
    fakeServer({
      "GET /api/auth/me": { ...RECRUITER, role: "interviewer" },
    });
    renderAt("/recruiter/users");
    expect(await screen.findByText("You do not have access to this page")).toBeInTheDocument();
  });

  it("shows an unknown /app address as a not-found page inside the workspace, linking to the Dashboard", async () => {
    signedIn();
    fakeServer({ "GET /api/auth/me": RECRUITER, "GET /api/dashboard": res(500, { detail: "not needed" }) });
    renderAt("/app/review-requests");
    expect(await screen.findByRole("heading", { level: 1, name: "Page not found" })).toBeInTheDocument();
    expect(screen.getByRole("navigation", { name: "Workspace" })).toBeInTheDocument();
    expect(screen.getByRole("main")).toContainElement(screen.getByRole("heading", { level: 1, name: "Page not found" }));
    expect(screen.getByRole("link", { name: "Back to the Dashboard" })).toHaveAttribute("href", "/app");
    expect(screen.getByText("/app/review-requests")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: /Open positions|Careers/i })).toBeNull();
  });

  it("still sends a visitor to the careers page from an unknown public address", async () => {
    fakeServer({ "GET /api/auth/me": res(401, { detail: "Not logged in" }), "GET /api/public/jobs": [] });
    renderAt("/no-such-page");
    expect(await screen.findByRole("heading", { name: /Open positions|Careers/i })).toBeInTheDocument();
    expect(screen.queryByText("Page not found")).toBeNull();
  });

  it("asks a signed-out visitor to an unknown /app address to sign in first", async () => {
    fakeServer({ "GET /api/auth/me": res(401, { detail: "Not logged in" }) });
    renderAt("/app/review-requests");
    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
  });
});

describe("where sign-in lands", () => {
  it("sends staff to the dashboard at /app and an interviewer to /app/jobs", () => {
    expect(homeFor({ role: "admin" })).toBe("/app");
    expect(homeFor({ role: "recruiter" })).toBe("/app");
    expect(homeFor({ role: "interviewer" })).toBe("/app/jobs");
  });

  it("lands a recruiter who signed in from /login on the dashboard", async () => {
    let loggedIn = false;
    fakeServer({
      "GET /api/auth/me": () => (loggedIn ? RECRUITER : res(401, { detail: "Not logged in" })),
      "POST /api/auth/login": () => {
        loggedIn = true;
        return RECRUITER;
      },
      "GET /api/dashboard": res(500, { detail: "down" }),
      "GET /api/jobs/queue": res(500, { detail: "down" }),
    });
    const user = userEvent.setup();
    renderAt("/login");
    await user.type(await screen.findByRole("textbox", { name: "Work email" }), "sara@example.com");
    await user.type(screen.getByLabelText("Password"), "correct horse battery");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    const nav = await screen.findByRole("navigation", { name: "Workspace" });
    expect(within(nav).getByRole("link", { name: "Dashboard" })).toHaveAttribute("aria-current", "page");
  });
});

describe("a 401 from any call", () => {
  it("returns to /login and says the session ended", async () => {
    signedIn();
    fakeServer({
      "GET /api/auth/me": RECRUITER,
      "GET /api/jobs": res(401, { detail: "Not logged in" }),
    });
    renderAt("/app/jobs");
    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
    expect(screen.getByText(/Your session ended/)).toBeInTheDocument();
  });

  it("is not triggered by a wrong password", async () => {
    const handler = vi.fn();
    setAuthHandlers({ onUnauthorized: handler });
    fakeServer({ "POST /api/auth/login": res(401, { detail: "Incorrect email or password" }) });
    await expect(api.login("a@b.c", "x")).rejects.toThrow("Incorrect email or password");
    expect(handler).not.toHaveBeenCalled();
  });
});

describe("the API client and CSRF", () => {
  it("sends the CSRF header on changes and not on reads", async () => {
    document.cookie = "cvere_csrf=abc123";
    expect(csrfToken()).toBe("abc123");
    const calls = fakeServer({ "GET /api/jobs": [], "POST /api/jobs/3/publish": {} });
    await api.jobs();
    await api.publishJob(3);
    expect(calls[0].headers["X-CSRF-Token"]).toBeUndefined();
    expect(calls[1].headers["X-CSRF-Token"]).toBe("abc123");
  });

  it("sends cookies with every call", async () => {
    fakeServer({ "GET /api/jobs": [] });
    await api.jobs();
    expect(fetch.mock.calls[0][1].credentials).toBe("same-origin");
  });

  it("no longer sends who is acting: the server knows", async () => {
    const calls = fakeServer({
      "POST /api/jobs/1/shortlist/bulk": { decided: [] },
      "POST /api/rubrics/4/approve": {},
      "POST /api/applications/5/reject": {},
    });
    await api.bulkDecision(1, [2], "shortlist", "a reason that is long enough");
    await api.approveRubric(4);
    await api.decide(5, "reject", "a reason that is long enough");
    for (const call of calls) {
      expect(call.body ?? "").not.toMatch(/decided_by|approved_by|edited_by|actor/);
    }
  });

  it("tells the app when the password must be changed", async () => {
    const handler = vi.fn();
    setAuthHandlers({ onPasswordChange: handler });
    fakeServer({ "GET /api/jobs": res(403, { detail: "password_change_required" }) });
    await expect(api.jobs()).rejects.toThrow();
    await waitFor(() => expect(handler).toHaveBeenCalled());
  });
});
