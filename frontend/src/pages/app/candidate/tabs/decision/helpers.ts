import type { BadgeTone } from "../../../../../components/ui/Badge";
import type { DecisionStatus, OfferStatus, Outcome, Packet } from "./types";

export const OUTCOME_LABELS: Record<Outcome, string> = { offer: "Make an offer", reject: "Reject", hold: "Put on hold" };

export const OUTCOME_ACTIONS: Record<Outcome, string> = {
  offer: "Propose the offer",
  reject: "Reject the candidate",
  hold: "Put on hold",
};

export const STATUS_LABELS: Record<DecisionStatus, string> = {
  proposed: "Waiting for approval",
  approved: "Approved",
  returned: "Returned",
  final: "Final",
};

export const STATUS_TONES: Record<DecisionStatus, BadgeTone> = {
  proposed: "info",
  approved: "success",
  returned: "neutral",
  final: "neutral",
};

export const OFFER_STATUS: Record<OfferStatus, string> = {
  sent: "Sent",
  accepted: "Accepted",
  declined: "Declined",
  withdrawn: "Withdrawn",
  expired: "Expired",
};

/** None of these is a failure: a declined or expired offer is the candidate's answer, so none is red. */
export const OFFER_TONES: Record<OfferStatus, BadgeTone> = {
  sent: "info",
  accepted: "success",
  declined: "neutral",
  withdrawn: "neutral",
  expired: "neutral",
};

export const MIN_REASON = 20;
export const MIN_NOTE = 10;
export const MIN_WITHDRAW = 10;

/** An offer when most interviewers said no, or a rejection when most said yes. The server decides
 *  again; this is what the form warns about before anything is sent. */
export function againstPanel(outcome: Outcome | "" | null, majority: string | null | undefined): boolean {
  return (outcome === "offer" && majority === "no") || (outcome === "reject" && majority === "yes");
}

export function mentionsPanel(reason: string | null | undefined): boolean {
  return /\b(panel|interviewers?)\b/i.test(reason || "");
}

export function level(value: number | null | undefined): string {
  return value == null ? "–" : Number(value).toFixed(1).replace(/\.0$/, "");
}

export function reasonProblem(outcome: Outcome, reason: string, majority: string | null | undefined, min = MIN_REASON): string | null {
  if ((reason || "").trim().length < min) return `Write a reason of at least ${min} characters.`;
  if (againstPanel(outcome, majority) && !mentionsPanel(reason))
    return "The reason must say that this goes against the panel's recommendation (mention the panel or the interviewers).";
  return null;
}

/** The next thing a person has to do, in plain words. Nothing happens on its own. */
export function nextStep(packet: Pick<Packet, "stage" | "can_decide" | "decision">, offerStatus?: OfferStatus | null): string {
  switch (packet.stage) {
    case "decision_pending":
      return `An admin other than ${packet.decision?.proposed_by ?? "the proposer"} approves or returns the offer.`;
    case "on_hold":
      return "Release the hold when the team is ready to decide.";
    case "offered":
      return offerStatus === "sent" ? "Wait for the candidate to answer the offer." : "Write, preview and send the approved offer.";
    case "hired":
      return "Nothing more to do: the candidate accepted the offer.";
    case "offer_declined":
      return "Nothing more to do: the candidate declined the offer.";
    case "rejected":
      return "Prepare, check and approve feedback for the candidate.";
    default:
      return packet.can_decide ? "Record a decision: make an offer, reject or put on hold." : "Finish the interviews before a decision.";
  }
}
