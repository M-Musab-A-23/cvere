import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useNavigate } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { duration, pageExit } from "../motion";
import { PageTransition, RouteExit, pageKey, screenGroup } from "./PageTransition";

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
    expect(screenGroup("/app/jobs")).toBe("workspace");
    expect(screenGroup("/login")).not.toBe(screenGroup("/"));
    expect(screenGroup("/login")).not.toBe(screenGroup("/app"));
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

type FakeAnimation = {
  keyframes: Keyframe[];
  options: KeyframeAnimationOptions;
  playState: AnimationPlayState;
  finished: Promise<void>;
  end: () => void;
  cancel: ReturnType<typeof vi.fn>;
  finish: ReturnType<typeof vi.fn>;
  effect: { getComputedTiming: () => { endTime: number } };
};

/** Stands in for the browser's element.animate, which jsdom does not have. */
function fakeAnimate() {
  const started: FakeAnimation[] = [];
  const animate = function (this: Element, keyframes: Keyframe[], options: KeyframeAnimationOptions) {
    let end = () => undefined as void;
    const a: FakeAnimation = {
      keyframes,
      options,
      playState: "running",
      finished: new Promise<void>((resolve) => (end = resolve)),
      end: () => {
        a.playState = "finished";
        end();
      },
      cancel: vi.fn(() => (a.playState = "idle")),
      finish: vi.fn(() => a.end()),
      effect: { getComputedTiming: () => ({ endTime: Number(options.delay ?? 0) + Number(options.duration) }) },
    };
    started.push(a);
    return a as unknown as Animation;
  };
  Object.defineProperty(Element.prototype, "animate", { value: animate, configurable: true, writable: true });
  return started;
}

function renderPage() {
  return render(
    <MemoryRouter initialEntries={["/page"]}>
      <Routes>
        <Route element={<PageTransition />}>
          <Route
            path="/page"
            element={
              <div>
                <h1>Title</h1>
                <p>First block</p>
                <p>Second block</p>
              </div>
            }
          />
        </Route>
      </Routes>
    </MemoryRouter>
  );
}

describe("the page enter", () => {
  afterEach(() => {
    vi.useRealTimers();
    delete (Element.prototype as { animate?: unknown }).animate;
  });

  it("raises each block in from a blur, 60ms apart, and ends opaque with no filter", () => {
    const started = fakeAnimate();
    renderPage();
    expect(started).toHaveLength(3);
    expect(started.map((a) => a.options.delay)).toEqual([0, 60, 120]);
    for (const a of started) {
      // Only the start is held, before the block's turn; afterwards the block is as it is.
      expect(a.options.fill).toBe("backwards");
      expect(a.keyframes.at(-1)).toMatchObject({ opacity: 1, filter: "blur(0px)", transform: "translateY(0)" });
    }
  });

  it("removes each animation once it has finished", async () => {
    const started = fakeAnimate();
    renderPage();
    await act(async () => started.forEach((a) => a.end()));
    for (const a of started) expect(a.cancel).toHaveBeenCalled();
  });

  it("finishes an animation whose clock stopped, so no block can stay faded", async () => {
    vi.useFakeTimers();
    const started = fakeAnimate();
    renderPage();
    started[1].playState = "paused";
    const planned = Math.max(...started.map((a) => a.effect.getComputedTiming().endTime));
    act(() => vi.advanceTimersByTime(planned + 999));
    expect(started[1].finish).not.toHaveBeenCalled();
    await act(async () => vi.advanceTimersByTime(2));
    for (const a of started) expect(a.finish).toHaveBeenCalled();
    for (const a of started) expect(a.cancel).toHaveBeenCalled();
  });
});
