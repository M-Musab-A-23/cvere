import type { BadgeTone } from "../../../../components/ui/Badge";
import type { Recommendation } from "./types";

export const RECOMMENDATION_LABELS: Record<Recommendation, string> = {
  strong_no: "Strong no",
  no: "No",
  yes: "Yes",
  strong_yes: "Strong yes",
};

/** A recommendation is an opinion, not a failure, so none of them is red. */
export const RECOMMENDATION_TONES: Record<Recommendation, BadgeTone> = {
  strong_no: "warning",
  no: "warning",
  yes: "success",
  strong_yes: "success",
};

export const PURPOSE_TONES: Record<string, BadgeTone> = {
  "verify a claim": "warning",
  "probe depth": "info",
  "fill a gap": "neutral",
};

export const PURPOSES = Object.keys(PURPOSE_TONES);
