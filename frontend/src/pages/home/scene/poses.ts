// Where every object in the 3D scene sits at each of the six steps. Plain data: the engine blends
// between these as the page scrolls. Units are scene units, about 7 wide and 6 tall.
//
// Step order: 0 Parse, 1 Assess, 2 Verify, 3 Blind, 4 Rank, 5 Decide. The hero shows step 1.

import type { Pose, Vec3 } from "./track";

type Opts = { r?: Vec3; s?: number; o?: number; tone?: number };
const pose = (x: number, y: number, z: number, { r = [0, 0, 0], s = 1, o = 1, tone = 0 }: Opts = {}): Pose => ({
  p: [x, y, z],
  r,
  s,
  o,
  tone,
});

export const HERO_STEP = 1;
export const CLAIM_COUNT = 5;

/** The CV page, on the left. It recedes as its claims take over. */
export const cvFrames: Pose[] = [
  pose(-1.9, 0, 0, { r: [0, 0.25, 0.06] }),
  pose(-2.2, 0, -0.4, { r: [0, 0.35, 0.06], s: 0.92 }),
  pose(-2.4, 0.3, -0.8, { r: [0, 0.4, 0.05], s: 0.82 }),
  pose(-1.9, 0, 0, { r: [0, 0.1, 0], tone: 0.4 }),
  pose(-2.9, 0, -1.4, { r: [0, 0.4, 0.05], s: 0.6, o: 0.35, tone: 1 }),
  pose(-3.1, 0, -1.8, { r: [0, 0.4, 0.05], s: 0.5, o: 0.15, tone: 1 }),
];

/** The name and photo block at the top of the CV. Blind lifts it away and it never returns. */
export const namePlateFrames: Pose[] = [
  pose(-1.9, 0.78, 0.09, { r: [0, 0.25, 0.06] }),
  pose(-2.2, 0.78, -0.31, { r: [0, 0.35, 0.06], s: 0.92 }),
  pose(-2.4, 1.08, -0.71, { r: [0, 0.4, 0.05], s: 0.82 }),
  pose(-1.9, 1.9, 0.5, { r: [0.4, 0.1, 0], s: 0.9, o: 0, tone: 1 }),
  pose(-1.9, 2.4, 0.5, { o: 0, tone: 1, s: 0.5 }),
  pose(-1.9, 2.4, 0.5, { o: 0, tone: 1, s: 0.5 }),
];

/** The order the five claims take at Rank: claim index to rank position (0 is top). */
const RANK_OF = [2, 0, 3, 1, 4];

/** Each claim card. Parse lines them up beside the CV, Verify makes room for the evidence, Blind
 *  turns the accent edge neutral, Rank sorts them and Decide lifts the chosen one. */
export function claimFrames(i: number): Pose[] {
  const y = 1.3 - i * 0.65;
  const rankY = 1.5 - RANK_OF[i] * 0.75;
  const chosen = RANK_OF[i] === 0;
  return [
    pose(0.7, y, 0, { r: [0, -0.12, 0] }),
    pose(0.95, y, 0.1, { r: [0, -0.2, 0] }),
    pose(0.45, y, 0, { r: [0, -0.15, 0] }),
    pose(0.45, y, 0, { r: [0, -0.1, 0], tone: 1 }),
    pose(0.6 + RANK_OF[i] * 0.05, rankY, 0.1, { r: [0, -0.14, 0], tone: chosen ? 0 : 0.6 }),
    chosen
      ? pose(0.05, 0.3, 0.8, { r: [0, -0.1, 0], s: 1.3, tone: 0 })
      : pose(0.6, rankY - 0.6, -0.6, { r: [0, -0.14, 0], s: 0.9, o: 0.12, tone: 1 }),
  ];
}

/** The agent's lens: appears at Assess on one claim, then moves down the list while Verify runs. */
export const lensFrames: Pose[] = [
  pose(1.0, 0.65, 0.5, { s: 0.6, o: 0 }),
  pose(1.15, 0.65, 0.55),
  pose(0.9, -0.65, 0.55, { s: 0.9 }),
  pose(0.9, -0.65, 0.55, { s: 0.6, o: 0 }),
  pose(0.9, -0.65, 0.55, { s: 0.6, o: 0 }),
  pose(0.9, -0.65, 0.55, { s: 0.6, o: 0 }),
];

/** Three evidence nodes (a repository, a record, a certificate page) that appear at Verify. The
 *  third is the unverifiable one and goes neutral. */
export function orbFrames(i: number): Pose[] {
  const y = [1.3, 0, -1.3][i];
  const tone = i === 2 ? 1 : 0;
  return [
    pose(3.5, y, -0.4, { s: 0.4, o: 0, tone }),
    pose(3.2, y, -0.2, { s: 0.8, o: 0.75, tone }),
    pose(3.0, y, 0.1, { s: 1, tone }),
    pose(3.5, y, -0.4, { s: 0.4, o: 0, tone }),
    pose(3.5, y, -0.4, { s: 0.4, o: 0, tone }),
    pose(3.5, y, -0.4, { s: 0.4, o: 0, tone }),
  ];
}

/** The uncertainty band beside each ranked claim. Overlapping bands read as a tie. */
export function bandFrames(i: number): Pose[] {
  const rankY = 1.5 - RANK_OF[i] * 0.75;
  const hidden = pose(2.6, rankY, 0, { o: 0, s: 0.4 });
  return [
    hidden,
    hidden,
    hidden,
    hidden,
    pose(2.6, rankY, 0.1),
    pose(2.6, rankY, -0.2, { o: 0.2, s: 0.8 }),
  ];
}

/** Two reviewer discs and a ring: the second pair of eyes that every offer needs. */
export const reviewFrames: Pose[] = [
  pose(2.9, 0.3, 0.3, { s: 0.4, o: 0 }),
  pose(2.9, 0.3, 0.3, { s: 0.4, o: 0 }),
  pose(2.9, 0.3, 0.3, { s: 0.4, o: 0 }),
  pose(2.9, 0.3, 0.3, { s: 0.4, o: 0 }),
  pose(2.9, 0.3, 0.3, { s: 0.4, o: 0 }),
  pose(2.2, 0.3, 0.9, { s: 0.9 }),
];

/** Relative widths of the five uncertainty bands, by claim index. */
export const BAND_WIDTHS = [0.9, 0.6, 1.1, 0.75, 1.3];
