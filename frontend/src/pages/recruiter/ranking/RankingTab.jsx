import { Fragment, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import Alert from "../../../components/Alert.jsx";
import Button from "../../../components/Button.jsx";
import EmptyState from "../../../components/EmptyState.jsx";
import { Loading } from "../../../components/Spinner.jsx";
import { api } from "../../../api.js";
import { formatDate } from "../../../utils/format.js";
import useLoad from "../../../utils/useLoad.js";
import ComparePanel from "./ComparePanel.jsx";
import DecisionModal from "./DecisionModal.jsx";
import {
  STAGES,
  TIERS,
  allowedFor,
  applyFilters,
  canCompare,
  hasFlag,
  rankDisplay,
} from "./helpers.js";

export const TIER_TONES = {
  strong_match: "ok",
  possible_match: "info",
  insufficient_evidence: "warn",
  unlikely_match: "",
};
const STABILITY_TONES = { stable: "ok", moderate: "warn", sensitive: "danger" };
const NO_FILTERS = { tier: "", stage: "", mustHaveGap: false, contradicted: false };
const ACTIONS = [
  ["shortlist", "Shortlist"],
  ["reject", "Reject"],
  ["undo", "Undo shortlist"],
  ["undo_reject", "Undo rejection"],
];

export function BandBar({ fit, band }) {
  const [low, high] = band;
  return (
    <span
      className="range-bar"
      role="img"
      aria-label={`Fit ${Math.round(fit)}, plausible range ${Math.round(low)} to ${Math.round(high)}`}
    >
      <span className="range-bar__band" style={{ left: `${low}%`, width: `${Math.max(high - low, 1)}%` }} />
      <span className="range-bar__fit" style={{ left: `${fit}%` }} />
    </span>
  );
}

export function Explanation({ item, rankAbove }) {
  const e = item.explanation;
  return (
    <div className="explain">
      <div>
        <h4>Top contributors</h4>
        <ul>
          {e.top_contributors.map((c) => (
            <li key={c.key}>
              {c.name}: level {c.level} (weight {Math.round(c.weight * 100)}%)
            </li>
          ))}
        </ul>
      </div>
      <div>
        <h4>{rankAbove ? `What separates them from rank ${rankAbove}` : "Separating dimensions"}</h4>
        {e.separating_dimensions.length === 0 ? (
          <p className="muted">{rankAbove ? "No difference in levels." : "Nobody ranked above."}</p>
        ) : (
          <ul>
            {e.separating_dimensions.map((s) => (
              <li key={s.key}>
                {s.name}: level {s.level ?? "none"} here, {s.level_above ?? "none"} above
              </li>
            ))}
          </ul>
        )}
      </div>
      <div>
        <h4>Flags and coverage</h4>
        <ul>
          <li>Coverage {Math.round(e.coverage * 100)}% of rubric weight</li>
          {e.must_have_gaps.map((f, i) => (
            <li key={`g${i}`}>{f.detail}</li>
          ))}
          {e.contradicted_claims.map((f, i) => (
            <li key={`c${i}`}>{f.detail} (claim {f.claim_id})</li>
          ))}
          {(e.ownership_checks ?? []).map((f, i) => (
            <li key={`o${i}`}>
              <span className="badge badge--warn">Check with candidate</span> {f.detail} (claim {f.claim_id})
            </li>
          ))}
          {item.suggestion_reasons.map((r) => (
            <li key={r}>{r}</li>
          ))}
        </ul>
      </div>
    </div>
  );
}

// Candidates with a must-have gap are never suggested; when the suggestions do not reach the
// target, the ranking lists them here instead, each with the gap named.
export function ConsiderWithGaps({ items, nameOf = (i) => i.label }) {
  const group = items.filter((i) => i.consider_with_gaps);
  if (group.length === 0) return null;
  return (
    <section className="card stack consider-gaps" aria-labelledby="consider-gaps-heading">
      <h3 id="consider-gaps-heading">Consider, with gaps</h3>
      <p className="muted">
        The suggestions do not reach the shortlist target. These candidates are possible matches but have a must-have gap,
        so they are not suggested automatically.
      </p>
      <ul>
        {group.map((i) => (
          <li key={i.application_id}>
            <Link to={`/recruiter/applications/${i.application_id}`}>{nameOf(i)}</Link>{" "}
            <span className="badge badge--warn">Must-have gap: {(i.gaps ?? []).join(", ")}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}

export default function RankingTab({ jobId }) {
  const [reveal, setReveal] = useState(false);
  const { data, error, loading, reload } = useLoad(() => api.ranking(jobId, reveal), [jobId, reveal]);
  const [filters, setFilters] = useState(NO_FILTERS);
  const [selected, setSelected] = useState(() => new Set());
  const [expanded, setExpanded] = useState(() => new Set());
  const [pendingDecision, setPendingDecision] = useState(null);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState(null);
  const [notice, setNotice] = useState(null);
  const [comparing, setComparing] = useState(null);

  const items = data?.candidates ?? [];
  const visible = useMemo(() => applyFilters(items, filters), [items, filters]);
  const chosen = items.filter((i) => selected.has(i.application_id));
  const missing = error?.status === 404;

  useEffect(() => setSelected(new Set()), [filters]);

  function toggle(set, setter, id) {
    const next = new Set(set);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    setter(next);
  }

  async function refresh() {
    setActionError(null);
    try {
      await api.refreshRanking(jobId);
      setNotice("Ranking refresh requested.");
      setTimeout(reload, 1500);
    } catch (err) {
      setActionError(err.message);
    }
  }

  async function confirm(reason) {
    setBusy(true);
    setActionError(null);
    try {
      await api.bulkDecision(
        jobId,
        chosen.map((i) => i.application_id),
        pendingDecision,
        reason
      );
      setNotice(`Recorded: ${pendingDecision} for ${chosen.length} candidate(s).`);
      setPendingDecision(null);
      setSelected(new Set());
      reload();
    } catch (err) {
      setActionError(err.message);
    } finally {
      setBusy(false);
    }
  }

  if (loading && !data) return <Loading />;

  return (
    <section className="stack" aria-labelledby="ranking-heading">
      <div className="page-head">
        <h2 id="ranking-heading">Ranking</h2>
        <div className="btn-row">
          <label className="check-inline">
            <input type="checkbox" checked={reveal} onChange={(e) => setReveal(e.target.checked)} /> Show candidate names
          </label>
          <Button to={`/recruiter/jobs/${jobId}/board`} variant="secondary" small>
            Pipeline board
          </Button>
          <Button variant="secondary" small onClick={refresh}>
            Refresh ranking
          </Button>
        </div>
      </div>
      <p className="muted" id="ranking-help">
        Tiers reflect evidence and uncertainty. Candidates marked tied are not meaningfully different.
      </p>
      {notice && <Alert variant="success">{notice}</Alert>}
      {actionError && !pendingDecision && <Alert variant="error">{actionError}</Alert>}
      {error && !missing && <Alert variant="error">{error.message}</Alert>}
      {missing && (
        <EmptyState title="No ranking yet">
          A ranking appears once at least one assessment for this job has finished.
        </EmptyState>
      )}

      {data && (
        <>
          <p className="muted">
            Ranked {formatDate(data.created_at)} · rubric version {data.rubric_version}{data.mode ? ` · ${data.mode} mode` : ""} · suggesting up
            to {data.shortlist_target} possible matches plus every strong match
          </p>

          <div className="filters" role="group" aria-label="Filters">
            <label>
              Tier
              <select value={filters.tier} onChange={(e) => setFilters({ ...filters, tier: e.target.value })}>
                <option value="">All tiers</option>
                {Object.entries(TIERS).map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Stage
              <select value={filters.stage} onChange={(e) => setFilters({ ...filters, stage: e.target.value })}>
                <option value="">All stages</option>
                {Object.entries(STAGES).map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
            <label className="check-inline">
              <input
                type="checkbox"
                checked={filters.mustHaveGap}
                onChange={(e) => setFilters({ ...filters, mustHaveGap: e.target.checked })}
              />{" "}
              Has must-have gap
            </label>
            <label className="check-inline">
              <input
                type="checkbox"
                checked={filters.contradicted}
                onChange={(e) => setFilters({ ...filters, contradicted: e.target.checked })}
              />{" "}
              Has contradicted claim
            </label>
          </div>

          <div className="btn-row" role="group" aria-label="Actions for selected candidates">
            {ACTIONS.map(([decision, label]) => (
              <Button
                key={decision}
                variant={decision === "reject" ? "danger" : "secondary"}
                small
                disabled={!allowedFor(chosen, decision)}
                onClick={() => {
                  setActionError(null);
                  setPendingDecision(decision);
                }}
              >
                {label}
              </Button>
            ))}
            <Button
              variant="secondary"
              small
              disabled={!canCompare(chosen.length)}
              onClick={() => setComparing(chosen.map((i) => i.application_id))}
            >
              Compare
            </Button>
            <span className="muted" aria-live="polite">
              {chosen.length} selected{!canCompare(chosen.length) && " · select 2 to 4 to compare"}
            </span>
          </div>

          {comparing && (
            <ComparePanel jobId={jobId} ids={comparing} reveal={reveal} onClose={() => setComparing(null)} />
          )}

          {visible.length === 0 ? (
            <p className="muted">No candidates match these filters.</p>
          ) : (
            <div className="table-wrap">
              <table className="data ranking" aria-describedby="ranking-help">
                <thead>
                  <tr>
                    <th scope="col">
                      <span className="visually-hidden">Select</span>
                    </th>
                    <th scope="col">Rank</th>
                    <th scope="col">Candidate</th>
                    <th scope="col">Tier</th>
                    <th scope="col" title="Fit on a 0 to 100 scale; the bar shows the plausible range given low-confidence and missing evidence">
                      Fit and range
                    </th>
                    <th scope="col">Coverage</th>
                    <th scope="col" title="How much the rank moves when every rubric weight changes by up to 15%">
                      Stability
                    </th>
                    <th scope="col">Flags</th>
                    <th scope="col">Stage</th>
                    <th scope="col">
                      <span className="visually-hidden">Details</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {visible.map((item) => {
                    const display = rankDisplay(item, items);
                    const index = items.indexOf(item);
                    const open = expanded.has(item.application_id);
                    const above = index > 0 ? items[index - 1].rank : null;
                    return (
                      <Fragment key={item.application_id}>
                        <tr className={display.tied ? "tied" : undefined}>
                          <td>
                            <input
                              type="checkbox"
                              aria-label={`Select ${item.label}`}
                              checked={selected.has(item.application_id)}
                              onChange={() => toggle(selected, setSelected, item.application_id)}
                            />
                          </td>
                          <td>
                            {display.tied ? (
                              <>
                                <strong>tied</strong> <span className="muted nowrap">{display.text}</span>
                              </>
                            ) : (
                              <strong>{display.text}</strong>
                            )}
                          </td>
                          <td>
                            <Link to={`/recruiter/applications/${item.application_id}`}>{item.name ?? item.label}</Link>
                            {item.name && <div className="muted">{item.label}</div>}
                            {item.suggested && <span className="badge badge--ok suggested">Suggested</span>}
                          </td>
                          <td>
                            <span className={`badge ${TIER_TONES[item.tier] ? `badge--${TIER_TONES[item.tier]}` : ""}`}>
                              {TIERS[item.tier]}
                            </span>
                          </td>
                          <td>
                            <strong>{Math.round(item.fit_adjusted)}</strong> <BandBar fit={item.fit_adjusted} band={item.band} />
                            <div className="muted">
                              {Math.round(item.band[0])}–{Math.round(item.band[1])}
                            </div>
                          </td>
                          <td>{Math.round(item.coverage * 100)}%</td>
                          <td>
                            <span
                              className={`badge badge--${STABILITY_TONES[item.stability.label]}`}
                              title={`Rank ${item.stability.min_rank} to ${item.stability.max_rank} when weights change`}
                            >
                              {item.stability.label}
                            </span>
                          </td>
                          <td>
                            {hasFlag(item, "must_have_gap") && <span className="badge badge--warn">Must-have gap</span>}{" "}
                            {hasFlag(item, "contradicted_claim") && <span className="badge badge--danger">Contradicted</span>}{" "}
                            {hasFlag(item, "ownership_check") && <span className="badge badge--warn">Check with candidate</span>}
                          </td>
                          <td>{STAGES[item.stage] ?? item.stage}</td>
                          <td>
                            <Button
                              variant="secondary"
                              small
                              aria-expanded={open}
                              aria-label={open ? `Hide explanation for ${item.label}` : `Why ${item.label} is ranked here`}
                              onClick={() => toggle(expanded, setExpanded, item.application_id)}
                            >
                              {open ? "Hide" : "Why"}
                            </Button>
                          </td>
                        </tr>
                        {open && (
                          <tr className="explain-row">
                            <td colSpan={10}>
                              <Explanation item={item} rankAbove={above} />
                            </td>
                          </tr>
                        )}
                      </Fragment>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
          <ConsiderWithGaps items={items} nameOf={(i) => i.name ?? i.label} />
        </>
      )}

      {pendingDecision && (
        <DecisionModal
          decision={pendingDecision}
          items={chosen}
          busy={busy}
          error={actionError}
          onCancel={() => setPendingDecision(null)}
          onConfirm={confirm}
        />
      )}
    </section>
  );
}
