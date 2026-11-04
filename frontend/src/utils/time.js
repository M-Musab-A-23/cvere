// Times from the interview endpoints are UTC ISO strings ("2026-11-12T10:00:00Z"). They are shown
// in a named time zone, and the zone is always written out.

export const DEFAULT_ZONE = "Asia/Karachi";

export function browserZone() {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
  } catch {
    return "UTC";
  }
}

function parts(iso, timeZone, options) {
  return new Intl.DateTimeFormat("en-GB", { timeZone, ...options }).format(new Date(iso));
}

// "GMT+5" for Asia/Karachi on that date.
export function zoneOffset(iso, timeZone) {
  const piece = new Intl.DateTimeFormat("en-GB", { timeZone, timeZoneName: "shortOffset" })
    .formatToParts(new Date(iso))
    .find((p) => p.type === "timeZoneName");
  return piece ? piece.value : "";
}

export function zoneLabel(timeZone, iso = new Date().toISOString()) {
  const offset = zoneOffset(iso, timeZone);
  return offset ? `${timeZone} (${offset})` : timeZone;
}

// "Thu 12 Nov, 15:00"
export function formatTime(iso, timeZone = DEFAULT_ZONE) {
  if (!iso) return "";
  return parts(iso, timeZone, {
    weekday: "short",
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  });
}

// "15:00"
export function formatClock(iso, timeZone = DEFAULT_ZONE) {
  return parts(iso, timeZone, { hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
}

// "Thursday 12 November 2026", the heading of a day of slots
export function formatDay(iso, timeZone = DEFAULT_ZONE) {
  return parts(iso, timeZone, { weekday: "long", day: "numeric", month: "long", year: "numeric" });
}

// "Thu 12 Nov, 15:00–16:00 (Asia/Karachi, GMT+5)"
export function formatRange(startIso, endIso, timeZone = DEFAULT_ZONE) {
  return `${formatTime(startIso, timeZone)}–${formatClock(endIso, timeZone)} (${timeZone}, ${zoneOffset(startIso, timeZone)})`;
}

// Group slots by their day in the zone, keeping their order.
export function byDay(slots, timeZone) {
  const groups = [];
  for (const slot of slots) {
    const day = formatDay(slot.starts_at, timeZone);
    const last = groups[groups.length - 1];
    if (last && last.day === day) last.slots.push(slot);
    else groups.push({ day, slots: [slot] });
  }
  return groups;
}
