import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useNavigate } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { duration, pageExit } from "../motion";
import { RouteExit, pageKey, screenGroup } from "./PageTransition";

describe("page transition keys", () => {
  it("treats /login and /register as one screen with one page key, so nothing runs between them", () => {
    expect(screenGroup("/login")).toBe("auth");
    expect(screenGroup("/register")).toBe("auth");
    expect(screenGroup("/register/")).toBe("auth");
    expect(pageKey("/login")).toBe(pageKey("/register"));
  });

  it("separates the public site, the sign-in page and the workspace", () => {
    expect(screenGroup("/")).toBe("site");
    expect(screenGroup("/careers/12/apply")).toBe("site");
    expect(screenGroup("/status/abc")).toBe("site");
    expect(screenGroup("/recruiter/jobs")).toBe("workspace");
    expect(screenGroup("/login")).not.toBe(screenGroup("/"));
    expect(screenGroup("/login")).not.toBe(screenGroup("/recruiter"));
    expect(screenGroup("/change-password")).toBe("/change-password");
  });

  it("gives every other page its own key", () => {
    expect(pageKey("/careers")).not.toBe(pageKey("/careers/1"));
    expect(pageKey("/careers/")).toBe(pageKey("/careers"));
  });

  it("follows the motion spec: a 240ms exit with blur", () => {
    expect(pageExit.transition.duration).toBe(duration.base);
    expect(duration.base).toBe(0.24);
    expect(pageExit.filter).toMatch(/blur/);
    expect(duration.stagger).toBe(0.06);
  });
});

function Nav() {
  const go = useNavigate();
  return (
    <>
      <button onClick={() => go("/register")}>to register</button>
      <button onClick={() => go("/login")}>to login</button>
    </>
  );
}

describe("RouteExit between /login and /register", () => {
  it("keeps the same page mounted, with no exit", async () => {
    let mounts = 0;
    function Page() {
      mounts += 1;
      return <p>auth page</p>;
    }
    const page = <Page />;
    render(
      <MemoryRouter initialEntries={["/login"]}>
        <Nav />
        <RouteExit>
          {(location) => (
            <Routes location={location}>
              <Route path="/login" element={page} />
              <Route path="/register" element={page} />
            </Routes>
          )}
        </RouteExit>
      </MemoryRouter>
    );
    const before = screen.getByText("auth page");
    await userEvent.click(screen.getByText("to register"));
    // The very same DOM node: it was neither unmounted for an exit nor mounted again.
    expect(screen.getByText("auth page")).toBe(before);
    await userEvent.click(screen.getByText("to login"));
    expect(screen.getByText("auth page")).toBe(before);
    expect(mounts).toBeGreaterThan(0);
  });
});
