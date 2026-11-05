import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import Alert from "../../components/Alert.jsx";
import EmptyState from "../../components/EmptyState.jsx";
import { Loading } from "../../components/Spinner.jsx";
import { api } from "../../api.js";
import { formatDateTime } from "../../utils/format.js";
import useLoad from "../../utils/useLoad.js";

const VERDICTS = {
  no_gap: "No gap was flagged overall at this step.",
  explained_by_fit:
    "Within each fit band the rates are alike: the overall gap goes with a difference in CV fit between the groups. Look at the evidence and the rubric rather than the shortlisting decisions.",
  persists_within_bands:
    "The gap is there between candidates of similar fit: look at the shortlisting decisions themselves.",
  cannot_tell: "No fit band has two groups of 10 or more, so the bands cannot tell whether fit explains the gap.",
};

function pct(value) {
  return value === null || value === undefined ? "–" : `${Math.round(value * 1000) / 10}%`;
}

function num(value, places = 2) {
  return value === null || value === undefined ? "–" : value.toFixed(places);
}

function pValue(p) {
  if (p === null || p === undefined) return "–";
  return p < 0.001 ? "< 0.001" : p.toFixed(3);
}

// A small scale from 0 to 1.25 with the 0.8 to 1.25 band shaded and a mark at the ratio.
export function BandMarker({ ratio, outside }) {
  if (ratio === null || ratio === undefined) return <span className="muted">–</span>;
  const max = 1.25;
  const at = Math.min(ratio, max) / max;
  return (
    <span className="impact">
      <span className={outside ? "impact__value impact__value--out" : "impact__value"}>{ratio.toFixed(2)}</span>
      <span
        className="impact__scale"
        role="img"
        aria-label={`Impact ratio ${ratio.toFixed(2)}, ${outside ? "outside" : "inside"} the 0.8 to 1.25 band`}
      >
        <span className="impact__band" style={{ left: `${(0.8 / max) * 100}%`, width: `${(0.45 / max) * 100}%` }} />
        <span className={outside ? "impact__mark impact__mark--out" : "impact__mark"} style={{ left: `${at * 100}%` }} />
      </span>
    </span>
  );
}

function GroupRow({ row, label }) {
  if (row.suppressed)
    return (
      <tr className="row--suppressed">
        <th scope="row">{label}</th>
        <td colSpan={7}>Insufficient sample (fewer than 10 people): not shown and not compared</td>
      </tr>
    );
  return (
    <tr className={row.outside_band ? "row--flagged" : undefined}>
      <th scope="row">
        {label} {row.outside_band && <span className="badge badge--warn">Flag</span>}
        {row.highest && <span className="muted"> (highest rate)</span>}
      </th>
      <td>{row.considered}</td>
      <td>{row.selected}</td>
      <td>{pct(row.rate)}</td>
      <td>
        <BandMarker ratio={row.impact_ratio} outside={row.outside_band} />
      </td>
      <td className={row.significant ? "cell--significant" : undefined}>
        {pValue(row.p_value)}
        {row.significant && <span className="badge badge--info">p &lt; 0.05</span>}
      </td>
      <td>
        {num(row.mean_fit, 1)} <span className="muted">(n={row.fit_count})</span>
      </td>
      <td>
        {num(row.mean_interview_level)} <span className="muted">(n={row.interview_count})</span>
      </td>
    </tr>
  );
}

function AttributeTable({ entry, labels }) {
  const prefer = entry.prefer_not;
  return (
    <section className="card stack" aria-label={entry.label}>
      <div className="row-between">
        <h3>{entry.label}</h3>
        {entry.flags.length > 0 && <span className="badge badge--warn">{entry.flags.length} flag{entry.flags.length > 1 ? "s" : ""}</span>}
      </div>
      {entry.status !== "ok" && <Alert variant="info">Not enough data to compare: fewer than two groups have 10 or more people.</Alert>}
      <div className="table-wrap">
        <table className="data">
          <thead>
            <tr>
              <th scope="col">Group</th>
              <th scope="col">Considered</th>
              <th scope="col">Selected</th>
              <th scope="col">Rate</th>
              <th scope="col">Impact ratio</th>
              <th scope="col">p-value</th>
              <th scope="col">Mean fit</th>
              <th scope="col">Mean interview level</th>
            </tr>
          </thead>
          <tbody>
            {entry.groups.map((row) => (
              <GroupRow key={row.group} row={row} label={labels[row.group] ?? row.group} />
            ))}
          </tbody>
        </table>
      </div>
      <p className="muted">
        Prefer not to say:{" "}
        {prefer.suppressed ? "fewer than 10" : prefer.count}
        {" "}(counted, never compared).
      </p>
      {entry.bands && <BandTable check={entry.bands} labels={labels} groups={entry.groups.map((g) => g.group)} />}
    </section>
  );
}

function BandCell({ row }) {
  if (!row || row.suppressed) return <td className="cell--suppressed">Insufficient sample</td>;
  return (
    <td className={row.outside_band ? "cell--flagged" : undefined}>
      {pct(row.rate)} <span className="muted">({row.selected} of {row.considered})</span>
      {row.impact_ratio !== null && <> · ratio {row.impact_ratio.toFixed(2)}</>}
      {row.outside_band && <span className="badge badge--warn">Flag</span>}
    </td>
  );
}

export function BandTable({ check, labels, groups }) {
  return (
    <div className="stack band-check" aria-label="Within fit bands">
      <h4>Within fit bands</h4>
      <p>
        <strong className={`verdict verdict--${check.verdict}`}>{VERDICTS[check.verdict]}</strong>
      </p>
      <div className="table-wrap">
        <table className="data">
          <thead>
            <tr>
              <th scope="col">Group</th>
              {check.bands.map((b) => (
                <th scope="col" key={b.band}>
                  Fit {b.band}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {groups.map((group) => (
              <tr key={group}>
                <th scope="row">{labels[group] ?? group}</th>
                {check.bands.map((b) => (
                  <BandCell key={b.band} row={b.groups.find((g) => g.group === group)} />
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {check.without_fit > 0 && <p className="muted">{check.without_fit} considered without a CV fit are not in any band.</p>}
    </div>
  );
}

function HowToRead() {
  return (
    <details className="card">
      <summary>
        <strong>How to read this page</strong>
      </summary>
      <ul>
        <li>
          Only candidates who chose to answer are included, and only in totals. No one here can see any candidate's answers.
        </li>
        <li>
          <strong>Rate</strong> is selected divided by considered. Candidates still waiting at a step are not counted.
        </li>
        <li>
          <strong>Impact ratio</strong> is a group's rate divided by the highest group's rate. It is flagged outside 0.8 to 1.25
          (the four-fifths rule).
        </li>
        <li>
          <strong>p-value</strong> (Fisher's exact test, each group against the others): under 0.05 means a gap this large would
          rarely happen by chance. With small groups, a flag with a large p-value may well be chance.
        </li>
        <li>Groups of fewer than 10 people are never shown or compared, to keep the figures meaningful and to protect privacy.</li>
        <li>
          <strong>A flag is a prompt to look closer, not proof of bias.</strong> The fit bands help tell a gap the CV evidence
          explains from one between candidates of similar fit.
        </li>
      </ul>
    </details>
  );
}

function FlagList({ flags, labels }) {
  if (!flags.length) return <Alert variant="success">No flags for this job.</Alert>;
  return (
    <Alert variant="warning" title={`${flags.length} flag${flags.length > 1 ? "s" : ""} for this job`}>
      <ul>
        {flags.map((f) => (
          <li key={`${f.transition}-${f.attribute}-${f.group}`}>
            {f.transition_label}, {f.attribute_label}: <strong>{labels[f.group] ?? f.group}</strong> impact ratio{" "}
            {f.impact_ratio === null ? "–" : f.impact_ratio.toFixed(2)}, p {pValue(f.p_value)}
            {f.band_verdict === "explained_by_fit" && " (explained by fit within bands)"}
            {f.band_verdict === "persists_within_bands" && " (persists within fit bands)"}
          </li>
        ))}
      </ul>
    </Alert>
  );
}

function Report({ jobId }) {
  const { data, error, loading } = useLoad(() => api.fairnessReport(jobId), [jobId]);
  const [step, setStep] = useState("applied_shortlisted");
  if (loading && !data) return <Loading />;
  if (error) return <Alert variant="error">{error.message}</Alert>;
  const transition = data.transitions.find((t) => t.key === step) ?? data.transitions[0];
  const labels = data.group_labels;
  return (
    <div className="stack">
      <p>
        <strong>{pct(data.response_rate)}</strong> of {data.applicants} applicants answered at least one question.{" "}
        <span className="muted">Generated {formatDateTime(data.generated_at)}.</span>
      </p>
      <FlagList flags={data.flags} labels={labels} />
      <div className="field">
        <label htmlFor="fairness-step">Step</label>
        <select id="fairness-step" value={transition.key} onChange={(e) => setStep(e.target.value)}>
          {data.transitions.map((t) => (
            <option key={t.key} value={t.key}>
              {t.label}
            </option>
          ))}
        </select>
      </div>
      <p className="muted">
        {transition.considered} considered at this step
        {transition.pending > 0 && `; ${transition.pending} still waiting, not counted`}.
      </p>
      {transition.attributes.map((entry) => (
        <AttributeTable key={entry.attribute} entry={entry} labels={labels} />
      ))}
    </div>
  );
}

export default function Fairness() {
  const [params, setParams] = useSearchParams();
  const { data: jobs, error, loading } = useLoad(() => api.fairnessSummary(), []);
  const chosen = Number(params.get("job")) || null;
  const jobId = chosen ?? (jobs && jobs.length ? (jobs.find((j) => j.flag_count) ?? jobs[0]).job_id : null);

  useEffect(() => {
    if (!chosen && jobId) setParams({ job: String(jobId) }, { replace: true });
  }, [chosen, jobId, setParams]);

  return (
    <div className="stack">
      <h1>Fairness monitor</h1>
      <p className="muted">
        Whether candidates from different groups move through each step at similar rates, from the answers candidates chose
        to give. Admins only.
      </p>
      <HowToRead />
      {loading && !jobs && <Loading />}
      {error && <Alert variant="error">{error.message}</Alert>}
      {jobs && jobs.length === 0 && <EmptyState title="No applications yet">The report appears once a job has applicants.</EmptyState>}
      {jobs && jobs.length > 0 && (
        <>
          <div className="field">
            <label htmlFor="fairness-job">Job</label>
            <select id="fairness-job" value={jobId ?? ""} onChange={(e) => setParams({ job: e.target.value })}>
              {jobs.map((j) => (
                <option key={j.job_id} value={j.job_id}>
                  {j.title}
                  {j.flag_count ? ` (${j.flag_count} flag${j.flag_count > 1 ? "s" : ""})` : ""}
                </option>
              ))}
            </select>
          </div>
          {jobId && <Report key={jobId} jobId={jobId} />}
        </>
      )}
    </div>
  );
}
