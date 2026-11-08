// Which of the two states the auth page is in, and where the blade sits for each. /login is the
// canonical sign-in route; /register is the request access state of the same page.

export type AuthMode = "signin" | "request";

export const AUTH_PATHS: Record<AuthMode, string> = { signin: "/login", request: "/register" };

export function modeForPath(pathname: string): AuthMode {
  return pathname.replace(/\/+$/, "") === AUTH_PATHS.request ? "request" : "signin";
}

// The blade is 830px wide inside a 1120px card and slides 500px to the left for request access.
// Written as fractions of the widths so the layout follows the card width.
export const CARD_WIDTH = 1120;
export const BLADE_WIDTH = 830;
export const BLADE_SHIFT = 500;
/** translateX of the blade, in percent of its own width (about 60.2). */
export const BLADE_SHIFT_PERCENT = (BLADE_SHIFT / BLADE_WIDTH) * 100;
/** The counter-translate of the inner layer (as wide as the card), in percent of its width. */
export const INNER_SHIFT_PERCENT = (BLADE_SHIFT / CARD_WIDTH) * 100;

export function bladeTransform(mode: AuthMode): string {
  return mode === "request" ? `translateX(-${BLADE_SHIFT_PERCENT}%)` : "translateX(0)";
}

export function innerTransform(mode: AuthMode): string {
  return mode === "request" ? `translateX(${INNER_SHIFT_PERCENT}%)` : "translateX(0)";
}

export function announcementFor(mode: AuthMode): string {
  return mode === "request" ? "Request access form" : "Sign in form";
}
