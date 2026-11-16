import type { VerifiedClaim } from "../types";

export type CvSectionId = "education" | "experience" | "projects" | "skills" | "credentials" | "links";

/** The CV sections in reading order, with the title each one is shown under. */
export const CV_SECTIONS: ReadonlyArray<{ id: CvSectionId; title: string }> = [
  { id: "education", title: "Education" },
  { id: "experience", title: "Experience" },
  { id: "projects", title: "Projects" },
  { id: "skills", title: "Skills" },
  { id: "credentials", title: "Credentials" },
  { id: "links", title: "Links" },
];

/** The section a claim is shown in. The server files links under credentials; here they get their
 *  own section so a person can find them. */
export function sectionOf(claim: Pick<VerifiedClaim, "section" | "kind">): CvSectionId | null {
  if (claim.kind === "link") return "links";
  const known = CV_SECTIONS.find((s) => s.id === claim.section);
  return known ? known.id : null;
}

/** The claims grouped by section in reading order; a section with no claims is left out. */
export function groupBySection(claims: readonly VerifiedClaim[]) {
  return CV_SECTIONS.map(({ id, title }) => ({
    id,
    title,
    claims: claims.filter((c) => sectionOf(c) === id),
  })).filter((group) => group.claims.length > 0);
}
