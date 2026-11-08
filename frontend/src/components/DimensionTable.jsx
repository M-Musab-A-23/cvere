import { useState } from "react";
import { Icon } from "./ui/Icon.tsx";
import VerdictBadge from "./VerdictBadge.jsx";

// Level as five pips, or "Insufficient evidence" when the level is null (never shown as 1).
export function Pips({ level }) {
  if (level == null) return <span className="muted">Insufficient evidence</span>;
  return (
    <span className="pips" role="img" aria-label={`Level ${level} of 5`}>
      {[1, 2, 3, 4, 5].map((n) => (
        <span key={n} className={`pip ${n <= level ? "pip--on" : ""}`.trim()} aria-hidden="true" />
      ))}
      <span className="pips__num" aria-hidden="true">
        {level}
      </span>
    </span>
  );
}

const SECTION_LABELS = {
  education: "Education",
  experience: "Experience",
  projects: "Projects",
  skills: "Skills",
  credentials: "Credentials",
};

function Detail({ dimension }) {
  const rationales = Object.entries(dimension.rationales || {});
  return (
    <div className="stack">
      {rationales.length === 0 && <p className="muted">No rationale recorded.</p>}
      {rationales.map(([section, text]) => (
        <p key={section}>
          <strong>{SECTION_LABELS[section] ?? section}:</strong> {text}
        </p>
      ))}
      {dimension.notes?.length > 0 && (
        <ul className="muted">
          {dimension.notes.map((note) => (
            <li key={note}>{note}</li>
          ))}
        </ul>
      )}
      {dimension.evidence.length > 0 ? (
        <ul className="evidence-list" aria-label="Cited evidence">
          {dimension.evidence.map((item) => (
            <li key={item.claim_id}>
              <VerdictBadge verdict={item.verdict} external={item.externally_supported} /> <span>{item.text}</span>
              {item.reason && <div className="muted">{item.reason}</div>}
            </li>
          ))}
        </ul>
      ) : (
        <p className="muted">No evidence is cited for this dimension.</p>
      )}
    </div>
  );
}

export default function DimensionTable({ dimensions }) {
  const [open, setOpen] = useState(() => new Set());
  const toggle = (key) =>
    setOpen((current) => {
      const next = new Set(current);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });

  return (
    <div className="table-wrap">
      <table className="data">
        <thead>
          <tr>
            <th scope="col">Dimension</th>
            <th scope="col">Weight</th>
            <th scope="col">Level</th>
            <th scope="col">Confidence</th>
            <th scope="col">
              <span className="visually-hidden">Flags</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {dimensions.map((dim) => {
            const expanded = open.has(dim.dimension_key);
            const panel = `detail-${dim.dimension_key}`;
            return [
              <tr key={dim.dimension_key}>
                <td>
                  <button
                    type="button"
                    className="link-button"
                    aria-expanded={expanded}
                    aria-controls={panel}
                    onClick={() => toggle(dim.dimension_key)}
                  >
                    <Icon name={expanded ? "chevron-down" : "chevron-right"} className="icon-inline" /> {dim.name}
                  </button>
                  {dim.must_have && <span className="muted"> (must have)</span>}
                </td>
                <td>{Math.round(dim.weight * 100)}%</td>
                <td>
                  <Pips level={dim.level} />
                </td>
                <td>{dim.confidence == null ? "–" : dim.confidence.toFixed(2)}</td>
                <td>
                  <span className="badge-row">
                    {dim.must_have_gap && <span className="badge badge--danger">Must-have gap</span>}
                    {dim.source === "fallback" && dim.level != null && (
                      <span className="badge badge--warn" title="Scored by keyword matching">
                        Fallback
                      </span>
                    )}
                  </span>
                </td>
              </tr>,
              expanded && (
                <tr key={`${dim.dimension_key}-detail`} id={panel}>
                  <td colSpan={5}>
                    <Detail dimension={dim} />
                  </td>
                </tr>
              ),
            ];
          })}
        </tbody>
      </table>
    </div>
  );
}
