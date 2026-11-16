import DimensionTable from "../../../components/DimensionTable.jsx";
import { api } from "../../../api.js";
import useLoad from "../../../utils/useLoad.js";
import { BandBar, Explanation } from "../../recruiter/ranking/RankingTab.jsx";
import { EvidenceList, FlagList } from "../../recruiter/candidate/parts.jsx";
import { MODE_LABELS } from "./constants";
import type { Assessment, RankItem, VerificationData } from "./types";

/** The summary a person sees first: fit, coverage, flags, the ranking explanation and the
 *  verification counts. Restyled section by section; until then it keeps its old markup. */
export function LegacyOverview({
  applicationId,
  result,
  rankItem,
  rankTotal,
  parsed,
}: {
  applicationId: string;
  result: Assessment | null | undefined;
  rankItem: RankItem | undefined;
  rankTotal: number;
  parsed: boolean;
}) {
  const hasScores = Boolean(result && result.dimensions.length > 0);
  const fit = result?.overall_fit;
  return (
    <div className="stack">
      {result && hasScores ? (
        <>
          <section className="card summary" aria-label="Summary">
            <div>
              <div className="muted">Fit (adjusted)</div>
              <div className="summary__value" data-testid="fit-adjusted">
                {result.fit_adjusted == null ? "–" : `${Math.round(result.fit_adjusted)} / 100`}
              </div>
              {rankItem && <BandBar fit={rankItem.fit_adjusted} band={rankItem.band} />}
            </div>
            <div>
              <div className="muted">Overall fit</div>
              <div className="summary__value">{fit == null ? "–" : `${fit.toFixed(1)} / 5`}</div>
            </div>
            <div>
              <div className="muted">Coverage</div>
              <div className="summary__value">{Math.round((result.coverage ?? 0) * 100)}%</div>
            </div>
            <div>
              <div className="muted">Rubric</div>
              <div className="summary__value">v{result.rubric_version}</div>
            </div>
            <div>
              <div className="muted">Scoring mode</div>
              <div className="summary__value" data-testid="mode">
                {(result.mode && MODE_LABELS[result.mode]) ?? result.mode ?? "–"}
              </div>
            </div>
          </section>
          <FlagList flags={result.flags} />
          {rankItem && (
            <section className="card" aria-label="Why this ranking">
              <h2>
                Rank {rankItem.rank} of {rankTotal}
              </h2>
              <Explanation item={rankItem} rankAbove={rankItem.rank > 1 ? rankItem.rank - 1 : null} />
            </section>
          )}
        </>
      ) : (
        <p className="muted">There are no scores to summarise yet.</p>
      )}
      {parsed && <LegacyVerificationSummary applicationId={applicationId} />}
    </div>
  );
}

function LegacyVerificationSummary({ applicationId }: { applicationId: string }) {
  const { data } = useLoad<VerificationData>(() => api.verification(applicationId) as Promise<VerificationData>, [applicationId]);
  if (!data) return null;
  if (data.status === "none") return <p className="muted">Verification: not run yet.</p>;
  const counts = data.counts ?? {};
  return (
    <p data-testid="verification-overview">
      <strong>Verification</strong> ({data.mode ?? "no mode"}): {counts.checks ?? 0} checks, {counts.supported ?? 0} supported,{" "}
      {counts.contradicted ?? 0} contradicted, {counts.unverifiable ?? 0} could not be checked.{" "}
      {(counts.externally_supported ?? 0) > 0 && <>{counts.externally_supported} confirmed by an outside source.</>}
    </p>
  );
}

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
