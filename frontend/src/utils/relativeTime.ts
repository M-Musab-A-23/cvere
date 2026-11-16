import { formatDateTime, parseServerDate } from "./format.js";

const UNITS: Array<[Intl.RelativeTimeFormatUnit, number]> = [
  ["year", 365 * 24 * 3600],
  ["month", 30 * 24 * 3600],
  ["week", 7 * 24 * 3600],
  ["day", 24 * 3600],
  ["hour", 3600],
  ["minute", 60],
];

const format = new Intl.RelativeTimeFormat("en-GB", { numeric: "auto" });

/** "just now", "5 minutes ago", "yesterday", "3 weeks ago". Empty when the date cannot be read. */
export function relativeTime(value: string | null | undefined, now: Date = new Date()): string {
  const date = parseServerDate(value);
  if (!date || Number.isNaN(date.getTime())) return "";
  const seconds = Math.round((date.getTime() - now.getTime()) / 1000);
  if (Math.abs(seconds) < 45) return "just now";
  for (const [unit, size] of UNITS) {
    if (Math.abs(seconds) >= size) return format.format(Math.round(seconds / size), unit);
  }
  return format.format(Math.round(seconds / 60), "minute");
}

/** The exact time, for a title attribute next to a relative time. */
export function exactTime(value: string | null | undefined): string {
  return formatDateTime(value);
}
