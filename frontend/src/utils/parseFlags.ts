// The security checks run while a CV is read (agents/parsing/schema.py: ParseFlag and Link). They
// come from the deterministic parser, never from the model. Every page that shows one reads its
// words and tone from here, so no raw code reaches the screen. The fields are optional on the
// responses: pages work the same before and after the server sends them.
import type { BadgeTone } from "../components/ui/Badge";

export type ParseSeverity = "LOW" | "MEDIUM" | "HIGH";

export type ParseFlag = {
  type: string;
  severity: ParseSeverity;
  /** Up to 300 characters of the candidate's own text. Untrusted: shown as plain text only. */
  snippet: string;
  page: number | null;
  bbox: number[] | null;
  method: string;
  action_taken: string;
};

/** A link from the parsed profile. A blocked link is never fetched and never made clickable. */
export type ProfileLink = {
  url: string | null;
  kind?: string;
  status?: "ok" | "blocked";
  label?: string | null;
  anchor?: string | null;
  page?: number | null;
};

/** The words for each kind of flag. A suspicious link has a key per check (type:method), since
 *  "suspicious link" alone does not say what to look at. */
export const PARSE_FLAG_LABELS: Record<string, string> = {
  hidden_text: "Hidden text",
  prompt_injection: "Instruction to the screener",
  unicode_trick: "Invisible characters",
  malicious_link: "Blocked link",
  suspicious_link: "Suspicious link",
  "suspicious_link:shortener": "Shortened link",
  "suspicious_link:anchor_mismatch": "Link text does not match the address",
  "suspicious_link:punycode": "Look-alike web address",
};

/** What the parser did with the text or link it flagged. */
export const PARSE_ACTION_LABELS: Record<string, string> = {
  removed: "Removed before screening",
  replaced: "Replaced before screening",
  stripped: "Invisible characters removed",
  quarantined: "Set aside, not screened",
  blocked: "Blocked, never opened",
  kept: "Kept, for you to check",
  passed: "Kept, for you to check",
};

/** HIGH is critical, MEDIUM a warning; LOW is neutral, like other things that are only worth a look. */
export const SEVERITY_TONES: Record<ParseSeverity, BadgeTone> = { HIGH: "danger", MEDIUM: "warning", LOW: "neutral" };

export const SEVERITY_LABELS: Record<ParseSeverity, string> = { HIGH: "High", MEDIUM: "Medium", LOW: "Low" };

const words = (code: string) => {
  const text = code.replace(/[_:-]+/g, " ").trim();
  return text.charAt(0).toUpperCase() + text.slice(1);
};

/** The label of a flag; an unknown type is turned into words rather than shown as it is. */
export function parseFlagLabel(flag: Pick<ParseFlag, "type" | "method">): string {
  return PARSE_FLAG_LABELS[`${flag.type}:${flag.method}`] ?? PARSE_FLAG_LABELS[flag.type] ?? words(flag.type);
}

export function parseActionLabel(action: string): string {
  return PARSE_ACTION_LABELS[action] ?? (action ? words(action) : "None");
}

export function severityTone(severity: string): BadgeTone {
  return SEVERITY_TONES[severity as ParseSeverity] ?? "neutral";
}

export function severityLabel(severity: string): string {
  return SEVERITY_LABELS[severity as ParseSeverity] ?? words(severity.toLowerCase());
}

/** The flags a person should look at: HIGH and MEDIUM. */
export function attentionFlagCount(flags: readonly Pick<ParseFlag, "severity">[] | null | undefined): number {
  return (flags ?? []).filter((f) => f.severity === "HIGH" || f.severity === "MEDIUM").length;
}

const ORDER: Record<string, number> = { HIGH: 0, MEDIUM: 1, LOW: 2 };

/** Most severe first, then in the order the parser found them. */
export function sortParseFlags<T extends Pick<ParseFlag, "severity">>(flags: readonly T[]): T[] {
  return flags
    .map((flag, i) => ({ flag, i }))
    .sort((a, b) => (ORDER[a.flag.severity] ?? 3) - (ORDER[b.flag.severity] ?? 3) || a.i - b.i)
    .map(({ flag }) => flag);
}

/** The blocked links of a parsed profile, read defensively: the profile is a free-form object. */
export function blockedLinks(profile: unknown): ProfileLink[] {
  const links = (profile as { links?: unknown } | null | undefined)?.links;
  if (!Array.isArray(links)) return [];
  return links.filter((l): l is ProfileLink => Boolean(l) && typeof l === "object" && (l as ProfileLink).status === "blocked");
}
