import { EvidenceList } from "./EvidenceList";
import type { Dimension } from "./types";

const SECTION_LABELS: Record<string, string> = {
  education: "Education",
  experience: "Experience",
  projects: "Projects",
  skills: "Skills",
  credentials: "Credentials",
};

/** What the assessment returned for one dimension: its reasoning per CV section, its notes and the
 *  claims it cites, each with the verdict the checks gave it. */
export function DimensionDetail({ dimension }: { dimension: Dimension }) {
  const rationales = Object.entries(dimension.rationales ?? {});
  return (
    <div className="flex flex-col gap-ds-sm">
      <div className="flex flex-col gap-1">
        <h4 className="text-label-m text-ink">Reasoning</h4>
        {rationales.length === 0 ? (
          <p className="m-0 text-body-s text-ink-muted">No reasoning recorded.</p>
        ) : (
          rationales.map(([section, text]) => (
            <p key={section} className="m-0 text-body-s text-ink-secondary">
              <strong className="font-semibold text-ink">{SECTION_LABELS[section] ?? section}:</strong> {text}
            </p>
          ))
        )}
        {dimension.notes?.length > 0 && (
          <ul className="m-0 list-disc pl-5 text-label-s text-ink-muted">
            {dimension.notes.map((note) => (
              <li key={note}>{note}</li>
            ))}
          </ul>
        )}
      </div>
      <div className="flex flex-col gap-1">
        <h4 className="text-label-m text-ink">Cited evidence</h4>
        <EvidenceList evidence={dimension.evidence} empty="No evidence is cited for this dimension." />
      </div>
    </div>
  );
}
