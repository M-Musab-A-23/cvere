import { Icon } from "./ui/Icon.tsx";
const VERDICTS = {
  supported: { label: "Supported", tone: "ok" },
  partly_supported: { label: "Partly supported", tone: "info" },
  contradicted: { label: "Contradicted", tone: "danger" },
  // Unverifiable is neutral on purpose: it means "not checked yet", not "false".
  unverifiable: { label: "Unverifiable", tone: "" },
  unchecked: { label: "Unchecked", tone: "" },
};

// `external` marks a verdict that a check against an outside source (not just the CV) supports.
export default function VerdictBadge({ verdict, external = false }) {
  const { label, tone } = VERDICTS[verdict] ?? { label: verdict, tone: "" };
  return (
    <>
      <span className={`badge ${tone ? `badge--${tone}` : ""}`.trim()}>{label}</span>
      {external && (
        <span className="badge badge--verified" title="Confirmed by a public source, not only by the CV">
          <Icon name="check" className="icon-inline" />
          verified
        </span>
      )}
    </>
  );
}
