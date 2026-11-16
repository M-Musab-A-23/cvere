import { zoneOffset } from "../../../../utils/time.js";

export type SlotForm = { stage_id: string; date: string; start: string; end: string; time_zone: string; split: boolean };

export type ExistingSlot = { id: number; starts_at: string; ends_at: string };

/** Minutes east of UTC for a zone on a date, read from "GMT+5" or "GMT+5:30"; 0 for "GMT". */
export function offsetMinutes(isoDate: string, zone: string): number {
  const label = zoneOffset(`${isoDate}T12:00:00Z`, zone) as string;
  const match = /GMT([+-])(\d{1,2})(?::(\d{2}))?/.exec(label);
  if (!match) return 0;
  const sign = match[1] === "-" ? -1 : 1;
  return sign * (Number(match[2]) * 60 + Number(match[3] ?? 0));
}

/** The window as UTC instants, read in the chosen time zone. */
export function windowOf(form: Pick<SlotForm, "date" | "start" | "end" | "time_zone">): { start: number; end: number } | null {
  if (!form.date || !form.start || !form.end) return null;
  const offset = offsetMinutes(form.date, form.time_zone) * 60_000;
  const start = Date.parse(`${form.date}T${form.start}:00Z`) - offset;
  const end = Date.parse(`${form.date}T${form.end}:00Z`) - offset;
  if (Number.isNaN(start) || Number.isNaN(end)) return null;
  return { start, end };
}

/** Why the window cannot be published, or null. The server checks again; these are the mistakes a
 *  person can see before sending: an end before the start, a time in the past, or an overlap with a
 *  slot already published. */
export function slotProblem(form: SlotForm, existing: readonly ExistingSlot[], now: number = Date.now()): string | null {
  if (!form.stage_id) return "Choose the interview stage.";
  if (!form.date) return "Choose a date.";
  const window = windowOf(form);
  if (!window) return "Enter a start and an end time.";
  if (window.end <= window.start) return "The end time must be after the start time.";
  if (window.start < now) return "This time has already passed. Choose a time in the future.";
  const clash = existing.find((s) => Date.parse(s.starts_at) < window.end && Date.parse(s.ends_at) > window.start);
  if (clash) return "This overlaps a slot you have already published. Remove that slot or choose another time.";
  return null;
}
