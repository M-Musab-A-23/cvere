// Which of the two states the auth page is in, and where the blade sits for each. /login is the
// canonical sign-in route; /register is the request access state of the same page.

export type AuthMode = "signin" | "request";

export const AUTH_PATHS: Record<AuthMode, string> = { signin: "/login", request: "/register" };

export function modeForPath(pathname: string): AuthMode {
  return pathname.replace(/\/+$/, "") === AUTH_PATHS.request ? "request" : "signin";
}

// The blade is a parallelogram 62% of the card wide, starting at the card's middle. For request
// access it slides its own width to the left, so its right edge ends at the middle. All of this
// is in fractions of the card width, so it scales with the card.
export const BLADE_LEFT = 0.5;
export const BLADE_WIDTH = 0.62;
/** The top edge of the parallelogram is 56% of the card wide; the slant adds 6% at the bottom. */
export const BLADE_TOP_EDGE = 0.56;
/** translateX of the blade, in percent of its own width. */
export const BLADE_SHIFT_PERCENT = 100;
/** The counter-translate of the inner layer (as wide as the card), in percent of its width: the
 *  distance the blade moves, which is its own width. */
export const INNER_SHIFT_PERCENT = BLADE_WIDTH * 100;

export function bladeTransform(mode: AuthMode): string {
  return mode === "request" ? `translateX(-${BLADE_SHIFT_PERCENT}%)` : "translateX(0)";
}

export function innerTransform(mode: AuthMode): string {
  return mode === "request" ? `translateX(${INNER_SHIFT_PERCENT}%)` : "translateX(0)";
}

export function announcementFor(mode: AuthMode): string {
  return mode === "request" ? "Request access form" : "Sign in form";
}
