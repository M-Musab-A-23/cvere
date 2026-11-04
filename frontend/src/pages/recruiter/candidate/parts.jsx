import Alert from "../../../components/Alert.jsx";
import VerdictBadge from "../../../components/VerdictBadge.jsx";

export const SECTIONS = [
  ["education", "Education"],
  ["experience", "Experience"],
  ["projects", "Projects"],
  ["skills", "Skills"],
  ["credentials", "Certifications, publications and links"],
];

export const MODE_LABELS = {
  holistic: "Holistic",
  checklist: "Checklist",
  hybrid: "Hybrid (checklist + evidence features)",
};

export function checkedBy(verifiedBy) {
  const list = Array.isArray(verifiedBy) ? verifiedBy : verifiedBy ? [verifiedBy] : [];
  return list.join(", ");
}

// The evidence the assessment found, grouped by CV section, each with its verdict.
export function EvidenceList({ evidence }) {
  return (
    <div className="stack">
      {SECTIONS.map(([section, title]) => {
        const items = evidence.filter((e) => e.section === section);
        if (items.length === 0) return null;
        return (
          <section key={section} aria-label={title}>
            <h3>{title}</h3>
            <ul className="evidence-list">
              {items.map((item) => (
                <li key={item.claim_id}>
                  <VerdictBadge verdict={item.verdict} external={item.externally_supported} /> <span>{item.text}</span>
                  <div className="muted">
                    {item.reason}
                    {checkedBy(item.verified_by) && ` (checked by ${checkedBy(item.verified_by)})`}
                  </div>
                  {item.notes?.map((note) => (
                    <div key={note} className="muted">
                      Note: {note}
                    </div>
                  ))}
                </li>
              ))}
            </ul>
          </section>
        );
      })}
      {evidence.length === 0 && <p className="muted">No evidence records yet.</p>}
    </div>
  );
}

export function FlagList({ flags }) {
  if (!flags.length) return null;
  return (
    <Alert variant="warning" title={`${flags.length} ${flags.length === 1 ? "flag" : "flags"} for review`}>
      <ul>
        {flags.map((flag, i) => (
          <li key={`${flag.type}-${i}`}>
            {flag.type === "ownership_check" && <span className="badge badge--warn">Check with candidate</span>}{" "}
            {flag.detail}
          </li>
        ))}
      </ul>
      <p className="muted">Flags are signals for you to look at. They never reject a candidate.</p>
    </Alert>
  );
}
