import { EMPLOYMENT_TYPES, parseServerDate } from "./format";

export function employmentLabel(type: string): string {
  return EMPLOYMENT_TYPES[type] ?? type;
}

/** "Closes 30 Nov" (or "Closes 30 Nov 2026" with the year), or null when the role has no closing date. */
export function closesLabel(closesAt: string | null, withYear = false): string | null {
  const date = parseServerDate(closesAt);
  if (!date || Number.isNaN(date.getTime())) return null;
  const text = date.toLocaleDateString("en-GB", { day: "numeric", month: "short", ...(withYear ? { year: "numeric" } : {}) });
  return `Closes ${text}`;
}

export type DescriptionBlock = { kind: "heading" | "paragraph"; text: string };

/** Splits a plain-text job description into paragraphs. A short line without closing punctuation
 *  that is followed by more text is treated as a section heading ("What you need"). */
export function describeJob(description: string): DescriptionBlock[] {
  const parts = description
    .split(/\n\s*\n/)
    .map((p) => p.trim())
    .filter(Boolean);
  return parts.map((text, i) => {
    const isHeading = text.length <= 60 && !text.includes("\n") && !/[.:;,!?]$/.test(text) && i < parts.length - 1;
    return { kind: isHeading ? "heading" : "paragraph", text } as DescriptionBlock;
  });
}
