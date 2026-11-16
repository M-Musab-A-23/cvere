import DimensionTable from "../../../components/DimensionTable.jsx";
import { EvidenceList } from "../../recruiter/candidate/parts.jsx";
import type { Assessment } from "./types";

/** The rubric scores and the evidence, as a table and a list. */
export function LegacyAssessment({ result }: { result: Assessment | null | undefined }) {
  const hasScores = Boolean(result && result.dimensions.length > 0);
  return (
    <div className="stack">
      {result && hasScores ? (
        <>
          <DimensionTable dimensions={result.dimensions} />
          <h2>Evidence</h2>
          <EvidenceList evidence={result.evidence} />
          {result.notes.length > 0 && (
            <details>
              <summary>Assessment notes ({result.notes.length})</summary>
              <ul className="muted">
                {result.notes.map((note) => (
                  <li key={note}>{note}</li>
                ))}
              </ul>
            </details>
          )}
        </>
      ) : (
        <p className="muted">There are no scores yet.</p>
      )}
    </div>
  );
}
