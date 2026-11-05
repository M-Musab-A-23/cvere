import { Link } from "react-router-dom";
import { RECOMMENDATION_LABELS, level } from "./helpers.js";

// CV level, each interviewer's level and the combined level of every dimension, side by side.
export function PacketTable({ packet }) {
  return (
    <table className="data packet-table" aria-label="CV and interview levels">
      <thead>
        <tr>
          <th scope="col">Dimension</th>
          <th scope="col">CV level</th>
          <th scope="col">Interviews</th>
          <th scope="col">Interview mean</th>
          <th scope="col">Combined</th>
        </tr>
      </thead>
      <tbody>
        {packet.dimensions.map((d) => (
          <tr key={d.key}>
            <th scope="row">
              {d.name}
              {d.must_have && <span className="badge badge--info"> must-have</span>}
            </th>
            <td>
              {level(d.cv_level)}
              {d.cv_confidence != null && <span className="muted"> ({Math.round(d.cv_confidence * 100)}% confident)</span>}
            </td>
            <td>
              {d.interview.length === 0 ? (
                <span className="muted">No interview rating</span>
              ) : (
                <ul className="plain-list">
                  {d.interview.map((i) => (
                    <li key={i.scorecard_id}>
                      {i.interviewer}: <strong>{i.level}</strong>
                    </li>
                  ))}
                </ul>
              )}
              {d.disagree && <span className="badge badge--warn">Interviewers disagree</span>}
            </td>
            <td>{level(d.interview_mean)}</td>
            <td>
              <strong>{level(d.combined_level)}</strong>
              {d.combined_source && <span className="muted"> ({d.combined_source})</span>}
            </td>
          </tr>
        ))}
      </tbody>
      <tfoot>
        <tr>
          <th scope="row">Fit (0–100)</th>
          <td>{level(packet.cv_fit)}</td>
          <td />
          <td />
          <td>
            <strong>{level(packet.combined_fit)}</strong>
          </td>
        </tr>
      </tfoot>
    </table>
  );
}

const ISSUE_LABELS = {
  must_have_gap: "Must-have gap",
  unaddressed_claim: "Claim not addressed",
  interviewers_disagree: "Interviewers disagree",
  bias_lint: "Bias-check warning",
};

export function OpenIssues({ issues }) {
  if (!issues.length) return <p className="muted">No open issues.</p>;
  return (
    <ul className="attention-list" aria-label="Open issues">
      {issues.map((i, n) => (
        <li key={`${i.type}-${n}`}>
          <span className="badge badge--warn">{ISSUE_LABELS[i.type] ?? i.type}</span> {i.detail}
        </li>
      ))}
    </ul>
  );
}

export function Recommendations({ counts, majority }) {
  return (
    <p>
      {["strong_yes", "yes", "no", "strong_no"].map((key) => (
        <span key={key} className="packet-count">
          {RECOMMENDATION_LABELS[key]}: <strong>{counts[key] ?? 0}</strong>
        </span>
      ))}
      {majority && (
        <span className="muted">
          {" "}
          · most interviewers said <strong>{majority}</strong>
        </span>
      )}
    </p>
  );
}

function BriefLine({ line, applicationId }) {
  const ref = line.refs?.[0] ?? {};
  const where = ref.dimension ? `dimension ${ref.dimension}` : ref.claim ? `claim ${ref.claim}` : ref.scorecard ? `scorecard ${ref.scorecard}` : "";
  return (
    <li>
      {line.text} <span className="muted">[{where}]</span>
      {ref.claim && applicationId && (
        <>
          {" "}
          <Link to={`/recruiter/applications/${applicationId}?tab=verification`}>claim</Link>
        </>
      )}
    </li>
  );
}

// The deterministic brief: every line says which dimension, claim or scorecard it comes from.
export function Brief({ brief, applicationId }) {
  return (
    <div className="two-col">
      <section aria-label="Strengths">
        <h4>Strengths</h4>
        <ul>
          {brief.strengths.map((l, n) => (
            <BriefLine key={n} line={l} applicationId={applicationId} />
          ))}
          {brief.strengths.length === 0 && <li className="muted">No scored dimension.</li>}
        </ul>
      </section>
      <section aria-label="Concerns">
        <h4>Concerns</h4>
        <ul>
          {brief.concerns.map((l, n) => (
            <BriefLine key={n} line={l} applicationId={applicationId} />
          ))}
          {brief.concerns.length === 0 && <li className="muted">None.</li>}
        </ul>
      </section>
    </div>
  );
}

export default function PacketView({ packet, applicationId }) {
  return (
    <div className="stack">
      <PacketTable packet={packet} />
      <p className="muted">
        Combined level = {packet.weights.interview} × interview mean + {packet.weights.cv} × CV level (the CV level alone
        where nobody rated the dimension, the interview mean alone where the CV has no level).
      </p>
      <section aria-label="Recommendations">
        <h3>Interviewers&apos; recommendations</h3>
        <Recommendations counts={packet.recommendations} majority={packet.panel_majority} />
      </section>
      <section aria-label="Open issues section">
        <h3>Open issues</h3>
        <OpenIssues issues={packet.open_issues} />
      </section>
      <section aria-label="Brief">
        <h3>Brief</h3>
        <Brief brief={packet.brief} applicationId={applicationId} />
      </section>
    </div>
  );
}
