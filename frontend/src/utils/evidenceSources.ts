// The places a rubric dimension may draw evidence from, in the order the editor lists them, and the
// words shown for each. The codes are what the server stores; only the labels reach the screen.

export const EVIDENCE_SOURCES = ["cv", "links", "code_repos", "publications", "certifications", "interview"] as const;

export type EvidenceSource = (typeof EVIDENCE_SOURCES)[number];

export const EVIDENCE_SOURCE_LABELS: Record<EvidenceSource, string> = {
  cv: "CV",
  links: "Links",
  code_repos: "Code repositories",
  publications: "Publications",
  certifications: "Certifications",
  interview: "Interview",
};

/** The label of a source; an unknown code is turned into words rather than shown as it is. */
export function evidenceSourceLabel(source: string): string {
  const known = EVIDENCE_SOURCE_LABELS[source as EvidenceSource];
  if (known) return known;
  const words = source.replace(/[_-]+/g, " ").trim();
  return words.charAt(0).toUpperCase() + words.slice(1);
}
