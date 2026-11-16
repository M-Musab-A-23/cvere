import { VerdictBadge } from "../../../components/ui/Badge";
import type { Evidence } from "./types";

/** The CV sections the evidence is grouped under, in reading order. */
export const SECTIONS: ReadonlyArray<readonly [string, string]> = [
  ["education", "Education"],
  ["experience", "Experience"],
  ["projects", "Projects"],
  ["skills", "Skills"],
  ["credentials", "Certifications, publications and links"],
];

/** The names of the checks that looked at a claim, for example "cv_internal, github_repo". */
export function checkedBy(verifiedBy: Evidence["verified_by"]): string {
  const list = Array.isArray(verifiedBy) ? verifiedBy : verifiedBy ? [verifiedBy] : [];
  return list.join(", ");
}

/** The evidence the assessment found, grouped by CV section, each claim with its verdict and the
 *  reason for it. Unverifiable is neutral and contradicted is red, as everywhere else. */
export function EvidenceList({ evidence, empty = "No evidence records yet." }: { evidence: readonly Evidence[]; empty?: string }) {
  if (evidence.length === 0) return <p className="m-0 text-body-s text-ink-muted">{empty}</p>;
  return (
    <div className="flex flex-col gap-ds-sm">
      {SECTIONS.map(([section, title]) => {
        const items = evidence.filter((e) => e.section === section);
        if (items.length === 0) return null;
        return (
          <section key={section} aria-label={title} className="flex flex-col gap-2">
            <h4 className="text-label-m text-ink">{title}</h4>
            <ul className="m-0 flex list-none flex-col gap-2 p-0">
              {items.map((item) => (
                <li key={item.claim_id ?? item.id} className="flex flex-col gap-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <VerdictBadge verdict={item.verdict} />
                    <span className="min-w-0 text-body-s text-ink">{item.text}</span>
                  </div>
                  <p className="m-0 text-label-s text-ink-muted">
                    {item.reason}
                    {checkedBy(item.verified_by) && ` (checked by ${checkedBy(item.verified_by)})`}
                    {item.externally_supported && " Confirmed by an outside source."}
                  </p>
                  {item.notes?.map((note) => (
                    <p key={note} className="m-0 text-label-s text-ink-muted">
                      Note: {note}
                    </p>
                  ))}
                </li>
              ))}
            </ul>
          </section>
        );
      })}
    </div>
  );
}
