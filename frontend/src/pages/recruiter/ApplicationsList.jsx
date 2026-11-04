import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import Alert from "../../components/Alert.jsx";
import Button from "../../components/Button.jsx";
import EmptyState from "../../components/EmptyState.jsx";
import { Loading } from "../../components/Spinner.jsx";
import { queueLabel } from "../../components/QueueIndicator.jsx";
import StatusBadge from "../../components/StatusBadge.jsx";
import { api } from "../../api.js";
import { formatDate } from "../../utils/format.js";
import useLoad from "../../utils/useLoad.js";

// Highest evidence-adjusted fit first; applications without a score go last, newest first.
export function sortByFit(rows) {
  return [...rows].sort((a, b) => {
    const x = a.fit_adjusted ?? -1;
    const y = b.fit_adjusted ?? -1;
    if (x !== y) return y - x;
    return String(b.created_at ?? "").localeCompare(String(a.created_at ?? "")) || b.id - a.id;
  });
}

export default function ApplicationsList({ jobId }) {
  const { data: loaded, error, loading, reload } = useLoad(
    () => api.jobApplications(jobId),
    [jobId]
  );
  const rows = useMemo(() => (loaded ? sortByFit(loaded) : loaded), [loaded]);
  const [actionError, setActionError] = useState(null);
  const [reparsing, setReparsing] = useState(null);

  // Parsing runs in the background; keep refreshing while any application is pending.
  const pending = rows?.some(
    (r) =>
      r.parse_status === "pending" ||
      ["pending", "running"].includes(r.assessment_status) ||
      ["pending", "running"].includes(r.verification_status)
  );
  useEffect(() => {
    if (!pending) return undefined;
    const timer = setInterval(reload, 5000);
    return () => clearInterval(timer);
  }, [pending, reload]);

  async function reparse(id) {
    setActionError(null);
    setReparsing(id);
    try {
      await api.reparse(id);
      reload();
    } catch (err) {
      setActionError(err.message);
    } finally {
      setReparsing(null);
    }
  }

  return (
    <section className="card" aria-labelledby="apps-heading">
      <h2 id="apps-heading">Applications</h2>
      {error && <Alert variant="error">{error.message}</Alert>}
      {actionError && <Alert variant="error">{actionError}</Alert>}
      {loading && !rows && <Loading />}
      {rows && rows.length === 0 && <EmptyState title="No applications yet" />}
      {rows && rows.length > 0 && (
        <div className="table-wrap">
          <table className="data">
            <thead>
              <tr>
                <th scope="col">Name</th>
                <th scope="col">Submitted</th>
                <th scope="col">CV parsing</th>
                <th scope="col">Verification</th>
                <th scope="col">Assessment</th>
                <th scope="col" title="Weighted level of every rubric dimension on a 0 to 100 scale; dimensions without evidence count as 0. The list is sorted by this.">
                  Fit (adjusted)
                </th>
                <th scope="col" title="Weighted mean level of the dimensions that had evidence, out of 5">
                  Fit
                </th>
                <th scope="col">Coverage</th>
                <th scope="col">Flags</th>
                <th scope="col">
                  <span className="visually-hidden">Actions</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.id}>
                  <td>
                    {row.candidate_name}
                    <br />
                    <span className="muted">{row.email}</span>
                  </td>
                  <td>{formatDate(row.created_at)}</td>
                  <td>
                    <StatusBadge status={row.parse_status} />
                    {row.parse_status === "pending" && queueLabel(row, "parse") && (
                      <div className="muted">{queueLabel(row, "parse")}</div>
                    )}
                    {row.parse_error && <div className="muted">{row.parse_error}</div>}
                  </td>
                  <td>
                    {row.verification_status ? (
                      <>
                        <StatusBadge status={row.verification_status} />
                        {row.verification_status === "pending" && queueLabel(row, "verify") && (
                          <div className="muted">{queueLabel(row, "verify")}</div>
                        )}
                        {row.verification_status === "done" && (
                          <div className="muted">{row.externally_supported ?? 0} confirmed</div>
                        )}
                      </>
                    ) : (
                      <span className="muted">–</span>
                    )}
                  </td>
                  <td>
                    {row.assessment_status ? (
                      <>
                        <StatusBadge status={row.assessment_status} />
                        {row.assessment_status === "pending" && queueLabel(row, "assess") && (
                          <div className="muted">{queueLabel(row, "assess")}</div>
                        )}
                      </>
                    ) : (
                      <span className="muted">–</span>
                    )}
                  </td>
                  <td>
                    {row.fit_adjusted == null ? "–" : <strong>{Math.round(row.fit_adjusted)}</strong>}
                  </td>
                  <td>{row.overall_fit == null ? "–" : row.overall_fit.toFixed(1)}</td>
                  <td>{row.coverage == null ? "–" : `${Math.round(row.coverage * 100)}%`}</td>
                  <td>{row.assessment_status === "done" ? row.flag_count : "–"}</td>
                  <td>
                    <Link to={`/recruiter/applications/${row.id}`}>Open</Link>{" "}
                    {["failed", "partial"].includes(row.parse_status) && (
                      <Button
                        variant="secondary"
                        small
                        busy={reparsing === row.id}
                        onClick={() => reparse(row.id)}
                        aria-label={`Reparse CV for ${row.candidate_name}`}
                      >
                        Reparse
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
