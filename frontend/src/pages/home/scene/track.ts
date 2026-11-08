// Poses and how they blend. Pure maths with no three.js in it, so it is tested on its own and
// stays out of the 3D chunk.

export type Vec3 = [number, number, number];

/** One object's pose at one step. `o` is opacity, `s` is uniform scale, `tone` runs from 0
 *  (accent) to 1 (neutral) for the evidence nodes, and `v` is three free channels that the object
 *  type reads (for a claim card: how much detail it shows, how far its verdict has lit up, and
 *  whether the rubric pips are showing; for the CV: how far the name block is covered). */
export type Pose = { p: Vec3; r: Vec3; s: number; o: number; tone: number; v: Vec3 };

export const STEP_COUNT = 6;

export function clamp(v: number, lo: number, hi: number): number {
  return Math.min(hi, Math.max(lo, v));
}

export function smoothstep(t: number): number {
  const x = clamp(t, 0, 1);
  return x * x * (3 - 2 * x);
}

const lerp = (a: number, b: number, t: number) => a + (b - a) * t;
const lerp3 = (a: Vec3, b: Vec3, t: number): Vec3 => [lerp(a[0], b[0], t), lerp(a[1], b[1], t), lerp(a[2], b[2], t)];

/** Blend two poses. */
export function mixPose(a: Pose, b: Pose, t: number): Pose {
  return { p: lerp3(a.p, b.p, t), r: lerp3(a.r, b.r, t), s: lerp(a.s, b.s, t), o: lerp(a.o, b.o, t), tone: lerp(a.tone, b.tone, t), v: lerp3(a.v, b.v, t) };
}

/** The pose at a scroll position. `progress` runs from 0 (first step) to frames.length - 1 (last);
 *  each whole number is exactly one step's pose and between them the motion eases in and out. */
export function samplePose(frames: readonly Pose[], progress: number): Pose {
  const last = frames.length - 1;
  if (last === 0) return frames[0];
  const x = clamp(progress, 0, last);
  const i = Math.min(Math.floor(x), last - 1);
  return mixPose(frames[i], frames[i + 1], smoothstep(x - i));
}

/** The step a scroll position belongs to: the nearest whole step. */
export function stepAt(progress: number, count = STEP_COUNT): number {
  return clamp(Math.round(progress), 0, count - 1);
}

/** Scroll progress (0 to count - 1) for a pinned section: `top` is the section's distance from
 *  the viewport top (negative once scrolled into), `scrollable` is its height minus the viewport. */
export function progressFromScroll(top: number, scrollable: number, count = STEP_COUNT): number {
  if (scrollable <= 0) return 0;
  return clamp(-top / scrollable, 0, 1) * (count - 1);
}

/** The scroll offset, within the pinned section, where a step is centred. */
export function scrollOffsetForStep(step: number, scrollable: number, count = STEP_COUNT): number {
  return (clamp(step, 0, count - 1) / (count - 1)) * scrollable;
}
