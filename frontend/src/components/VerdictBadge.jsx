const VERDICTS = {
  supported: { label: "Supported", tone: "ok" },
  partly_supported: { label: "Partly supported", tone: "info" },
  contradicted: { label: "Contradicted", tone: "danger" },
  // Unverifiable is neutral on purpose: it means "not checked yet", not "false".
  unverifiable: { label: "Unverifiable", tone: "" },
  unchecked: { label: "Unchecked", tone: "" },
};

export default function VerdictBadge({ verdict }) {
  const { label, tone } = VERDICTS[verdict] ?? { label: verdict, tone: "" };
  return <span className={`badge ${tone ? `badge--${tone}` : ""}`.trim()}>{label}</span>;
}
