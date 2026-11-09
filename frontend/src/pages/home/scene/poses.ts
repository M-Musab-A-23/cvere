// Where every object in the 3D scene sits at each of the six steps, and in the hero. Plain data:
// the engine blends between these as the page scrolls. Units are scene units; a card element is
// laid out in CSS pixels and scaled by 0.01, so a 250px card is 2.5 units wide.
//
// Step order: 0 Parse, 1 Assess, 2 Verify, 3 Blind, 4 Rank, 5 Decide.
//
// The `v` channels (see track.ts):
//   claim card  [detail 0..1, verdict lit 0..1, rubric pips 0..1]
//   CV          [name block covered 0..1, 0, 0]
//   everything else ignores them.

import type { Pose, Vec3 } from "./track";

type Opts = { r?: Vec3; s?: number; o?: number; tone?: number; v?: Vec3 };
export const pose = (x: number, y: number, z: number, { r = [0, 0, 0], s = 1, o = 1, tone = 0, v = [0, 0, 0] }: Opts = {}): Pose => ({
  p: [x, y, z],
  r,
  s,
  o,
  tone,
  v,
});

export const CLAIM_COUNT = 5;
/** Pixels of an element per scene unit. */
export const PX_PER_UNIT = 100;

/** Element sizes in CSS pixels (width; height is whatever the content makes it). */
export const WIDTHS = { cv: 176, claim: 250, lens: 112, pill: 168, review: 228 } as const;

/** What each claim says, and its evidence verdict once Verify has run. */
export const CLAIMS = [
  { id: "SKILL-PYTHON", text: "Python, used in 2 shipped projects and 3 years of work.", verdict: "supported", level: 4 },
  { id: "EXP-0", text: "Backend intern for 8 months, building APIs in Python.", verdict: "supported", level: 3 },
  { id: "PROJ-1", text: "Built an async booking API with PostgreSQL and 140 tests.", verdict: "partly_supported", level: 3 },
  { id: "EDU-0", text: "BSc Computer Science, 2021 to 2025.", verdict: "supported", level: 4 },
  { id: "CERT-0", text: "AWS Cloud Practitioner certificate.", verdict: "unverifiable", level: 2 },
] as const;

/** The evidence each node stands for. The third cannot be checked, so it stays neutral. */
export const EVIDENCE = ["github.com/…/booking-api", "doi.org/10.…", "credly.com/…"] as const;
/** Which claim each evidence node is tied to. */
export const EVIDENCE_CLAIM = [2, 0, 4] as const;

/** The order the claims take at Rank: claim index to rank position (0 is top). */
const RANK_OF = [2, 0, 3, 1, 4];

/** Height of claim i in the lined-up column (Assess and Verify). */
const stackY = (i: number) => 2.92 - i * 1.46;

// ---- CV page -------------------------------------------------------------------------------

export const cvFrames: Pose[] = [
  pose(-2.35, 0, 0, { r: [0, 0.22, 0.05] }),
  pose(-2.7, 0, -0.5, { r: [0, 0.32, 0.05], s: 0.88 }),
  pose(-2.85, 0.1, -0.9, { r: [0, 0.38, 0.04], s: 0.8 }),
  // Blind: the CV comes forward and the name block is covered.
  pose(-1.7, 0, 0.6, { r: [0, 0.08, 0.02], s: 1.2, v: [1, 0, 0] }),
  pose(-3.0, 0, -1.4, { r: [0, 0.38, 0.04], s: 0.62, o: 0.3, v: [1, 0, 0] }),
  pose(-3.2, 0, -1.8, { r: [0, 0.38, 0.04], s: 0.5, o: 0.12, v: [1, 0, 0] }),
];
export const cvHero = pose(-1.8, -0.3, 0, { r: [0, 0.16, 0.08], s: 1.02 });

// ---- Claim cards ---------------------------------------------------------------------------

/** Parse: short chips fanned out of the CV. Assess: full cards lined up with their rubric level.
 *  Verify: verdicts light up and the column moves left to make room for evidence. Blind: dimmed so
 *  the CV leads. Rank: compact and sorted. Decide: the chosen one is lifted and the rest recede. */
export function claimFrames(i: number): Pose[] {
  const rank = RANK_OF[i];
  const chosen = rank === 0;
  const stack = stackY(i);
  return [
    pose(0.55, 1.87 - i * 0.72, 0, { r: [0, -0.1, 0], s: 0.9, v: [0, 0, 0] }),
    pose(1.0, stack, 0.1, { r: [0, -0.16, 0], v: [1, 0, 1] }),
    pose(0.45, stack, 0, { r: [0, -0.12, 0], v: [1, 1, 0.6] }),
    pose(0.85, stack * 0.9, -0.6, { r: [0, -0.1, 0], o: 0.28, s: 0.92, v: [1, 1, 0] }),
    pose(-0.35, 2.05 - rank * 1.02, 0.1, { r: [0, -0.1, 0], v: [0.15, 1, 0] }),
    chosen
      ? pose(0.1, 0.55, 0.9, { r: [0, -0.06, 0], s: 1.2, v: [1, 1, 1] })
      : pose(-0.2, 1.6 - rank * 0.62, -0.8, { r: [0, -0.1, 0], s: 0.8, o: 0.12, v: [0.1, 1, 0] }),
  ];
}
/** The hero shows three of the five claims, stacked beside the CV. */
export function claimHero(i: number): Pose {
  const slot = [0, -1, 1, -1, 2][i];
  if (slot < 0) return pose(0.6, 0, -1, { o: 0, s: 0.5 });
  return pose(0.75, 2.0 - slot * 1.45, 0.1 + slot * 0.05, { r: [0, -0.14, [-0.05, 0.03, -0.03][slot]], v: [1, 1, 0] });
}

// ---- Lens ----------------------------------------------------------------------------------

export const lensFrames: Pose[] = [
  pose(2.45, stackY(1) - 0.1, 0.7, { s: 0.4, o: 0 }),
  pose(2.45, stackY(1) - 0.1, 0.8, { s: 0.75 }),
  pose(2.2, stackY(2) - 0.05, 0.9, { s: 0.6 }),
  pose(2.2, stackY(2), 0.8, { s: 0.4, o: 0 }),
  pose(2.2, stackY(2), 0.8, { s: 0.4, o: 0 }),
  pose(2.2, stackY(2), 0.8, { s: 0.4, o: 0 }),
];
export const lensHero = pose(1.7, 0.2, 0.9, { s: 0.75 });

// ---- Evidence nodes and their labels --------------------------------------------------------

/** Solid sky-blue discs that appear at Verify. The third is neutral. */
export function orbFrames(i: number): Pose[] {
  const y = stackY(EVIDENCE_CLAIM[i]);
  const tone = i === 2 ? 1 : 0;
  const off = pose(3.3, y, -0.4, { s: 0.4, o: 0, tone });
  return [off, pose(3.1, y, -0.2, { s: 0.7, o: 0.0, tone }), pose(2.75, y, 0.1, { tone }), off, off, off];
}
export function orbHero(i: number): Pose {
  // Level with the claim each one is tied to (claims 2, 0 and 4 sit in slots 1, 0 and 2).
  const y = [0.55, 2.0, -0.9][i];
  return pose(2.55, y, 0.1, { tone: i === 2 ? 1 : 0 });
}
/** The label that names each node's source: above and to its left. */
export function pillFrames(i: number): Pose[] {
  const y = stackY(EVIDENCE_CLAIM[i]) + 0.62;
  const off = pose(2.9, y, 0, { s: 0.7, o: 0, tone: i === 2 ? 1 : 0 });
  return [off, off, pose(2.85, y, 0.2, { tone: i === 2 ? 1 : 0 }), off, off, off];
}
/** The hero has no labels: they would sit on the cards' status badges. */
export function pillHero(i: number): Pose {
  return pose(1.6, 0, 0.4, { o: 0, tone: i === 2 ? 1 : 0 });
}

// ---- Rank bars -----------------------------------------------------------------------------

/** The score bar and uncertainty band beside each ranked claim. Overlapping bands read as a tie. */
export function bandFrames(i: number): Pose[] {
  const y = 2.05 - RANK_OF[i] * 1.02;
  const hidden = pose(2.55, y, 0, { o: 0, s: 0.6 });
  return [hidden, hidden, hidden, hidden, pose(2.55, y, 0.1), pose(2.55, y, -0.3, { o: 0.15, s: 0.85 })];
}
export function bandHero(): Pose {
  return pose(2.5, 0, -1, { o: 0, s: 0.5 });
}
/** Score centre and half-width of each band as a share of the rail, by claim index. */
export const BANDS = [
  { centre: 0.62, half: 0.17 },
  { centre: 0.82, half: 0.11 },
  { centre: 0.55, half: 0.2 },
  { centre: 0.7, half: 0.14 },
  { centre: 0.36, half: 0.24 },
] as const;

// ---- Human approval marker (Decide) --------------------------------------------------------

export const reviewFrames: Pose[] = [
  pose(0.2, -1.3, 1, { s: 0.6, o: 0 }),
  pose(0.2, -1.3, 1, { s: 0.6, o: 0 }),
  pose(0.2, -1.3, 1, { s: 0.6, o: 0 }),
  pose(0.2, -1.3, 1, { s: 0.6, o: 0 }),
  pose(0.2, -1.3, 1, { s: 0.6, o: 0 }),
  pose(0.35, -0.75, 1.1),
];
export const reviewHero = pose(0.2, -1.3, 1, { s: 0.6, o: 0 });

/** Rings drawn slowly behind everything. */
export const RING_RADII = [3.0, 2.15] as const;
