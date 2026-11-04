const TONES = {
  open: "ok",
  approved: "ok",
  parsed: "ok",
  done: "ok",
  running: "info",
  draft: "info",
  pending: "info",
  generating: "info",
  partial: "warn",
  failed: "danger",
  skipped: "",
  closed: "",
};

export default function StatusBadge({ status, children }) {
  const tone = TONES[status] ?? "";
  return <span className={`badge ${tone ? `badge--${tone}` : ""}`.trim()}>{children ?? status}</span>;
}
