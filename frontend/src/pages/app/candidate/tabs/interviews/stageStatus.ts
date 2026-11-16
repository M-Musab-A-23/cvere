import type { BadgeTone } from "../../../../../components/ui/Badge";
import type { Booking, Invitation } from "../../../interviews/shared/types";

export type StageStatus = { label: string; tone: BadgeTone };

/** Where one interview stage stands for a candidate: not invited, invited and waiting for a time,
 *  or booked. "Not invited" is neutral: nothing is wrong. */
export function stageStatus(invitation: Invitation | null, booking: Booking | undefined): StageStatus {
  if (booking) return { label: "Booked", tone: "success" };
  if (invitation) return { label: "Invited, not booked", tone: "info" };
  return { label: "Not invited", tone: "neutral" };
}

/** The stages a candidate can be invited to: from shortlisted on. */
export const INVITABLE_STAGES = ["shortlisted", "interview_scheduled", "interviewed"];
export const MIN_REASON = 10;
