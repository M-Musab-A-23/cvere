// Page transitions, as in the motion spec (src/motion.ts): the old page fades and blurs out in
// 240ms, then the new page's top-level blocks rise in one after another, 60ms apart. People who
// ask for reduced motion get an opacity-only fade.
//
// Two layers, so that the parts of the screen that do not change stay still:
//  - RouteExit wraps all routes and animates the whole screen out when the URL moves to another
//    group (public site, sign-in, workspace).
//  - PageTransition sits in each layout around its <Outlet> and animates the page area when the URL
//    moves within the group.
// /login and /register are one group and have no page transition of their own: the sign-in page
// stays mounted and its blade slides.
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { type ReactNode, useLayoutEffect, useRef } from "react";
import { useLocation, useOutlet } from "react-router-dom";
import { duration, ease, pageExit, reduced } from "../motion";
import { AUTH_PATHS } from "../pages/auth/authMode";

const AUTH_PATH_SET = new Set(Object.values(AUTH_PATHS));
const clean = (pathname: string) => (pathname.replace(/\/+$/, "") || "/");

/** The screen-level group a path belongs to. Moving between two paths of the same group does not
 *  run the whole-screen exit. */
export function screenGroup(pathname: string): string {
  const path = clean(pathname);
  if (AUTH_PATH_SET.has(path)) return "auth";
  // The old /recruiter base only redirects to /app; it counts as the workspace so the redirect does
  // not fade the screen out and in.
  if (["/app", "/recruiter"].some((p) => path === p || path.startsWith(`${p}/`))) return "workspace";
  if (path === "/" || ["/careers", "/application", "/status"].some((p) => path === p || path.startsWith(`${p}/`))) return "site";
  return path;
}

/** The key of a page inside a layout. It changes with every URL, except that sign-in and request
 *  access share one key so that no transition runs between them. */
export function pageKey(pathname: string): string {
  const path = clean(pathname);
  return AUTH_PATH_SET.has(path) ? "auth" : path;
}

const exitFor = (reduce: boolean | null) => (reduce ? { opacity: 0, transition: { duration: duration.base } } : pageExit);

/** Fades the whole screen out when the URL moves to another group. The entering page animates
 *  itself (PageTransition), and the sign-in page has its own entrance. */
export function RouteExit({ children }: { children: (location: ReturnType<typeof useLocation>) => ReactNode }) {
  const location = useLocation();
  const reduce = useReducedMotion();
  return (
    <AnimatePresence mode="wait" initial={false}>
      <motion.div key={screenGroup(location.pathname)} exit={exitFor(reduce)}>
        {children(location)}
      </motion.div>
    </AnimatePresence>
  );
}

/** Runs the enter animation on the blocks of a page: each top-level block (or, when the page is a
 *  single wrapper, each of its children) rises in with a 60ms stagger. It uses the browser's own
 *  Web Animations (no inline styles are left behind, which matters because a leftover filter or
 *  transform would break position: sticky and fixed), and the Motion tokens for timing. */
function EnterStagger({ children }: { children: ReactNode }) {
  const root = useRef<HTMLDivElement>(null);
  const reduce = useReducedMotion();
  useLayoutEffect(() => {
    const host = root.current;
    if (!host) return;
    let blocks = Array.from(host.children) as HTMLElement[];
    if (blocks.length === 1 && blocks[0].children.length > 1) blocks = Array.from(blocks[0].children) as HTMLElement[];
    blocks = blocks.slice(0, 12).filter((el) => typeof el.animate === "function");
    const ms = (s: number) => Math.round(s * 1000);
    const animations = blocks.map((el, i) =>
      reduce
        ? el.animate([{ opacity: 0 }, { opacity: 1 }], { duration: ms(reduced.show.transition.duration), fill: "backwards" })
        : el.animate(
            [
              { opacity: 0, transform: "translateY(16px)", filter: "blur(8px)" },
              { opacity: 1, transform: "translateY(0)", filter: "blur(0px)" },
            ],
            { duration: ms(duration.enter), delay: i * ms(duration.stagger), easing: `cubic-bezier(${ease.out.join(",")})`, fill: "backwards" }
          )
    );
    // Every block ends as it is without the animation: fully opaque, with no filter or transform.
    // "backwards" fill holds only the start before each block's turn, and once an animation
    // finishes it is removed. If one has not finished well after its planned end (its clock was
    // paused, or frames were not drawn), it is finished then, so a block can never stay faded.
    animations.forEach((a) => a.finished.then(() => a.cancel(), () => undefined));
    const planned = Math.max(0, ...animations.map((a) => Number(a.effect?.getComputedTiming().endTime) || 0));
    const guard = window.setTimeout(() => animations.forEach((a) => (a.playState === "running" || a.playState === "paused") && a.finish()), planned + 1000);
    return () => {
      window.clearTimeout(guard);
      animations.forEach((a) => a.cancel());
    };
  }, [reduce]);
  return (
    <div ref={root} style={{ display: "contents" }}>
      {children}
    </div>
  );
}

/** Put this where a layout renders its <Outlet />. */
export function PageTransition() {
  const outlet = useOutlet();
  const { pathname } = useLocation();
  const reduce = useReducedMotion();
  return (
    <AnimatePresence mode="wait" initial={false}>
      <motion.div key={pageKey(pathname)} exit={exitFor(reduce)}>
        <EnterStagger>{outlet}</EnterStagger>
      </motion.div>
    </AnimatePresence>
  );
}
