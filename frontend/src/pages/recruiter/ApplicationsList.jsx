import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import Alert from "../../components/Alert.jsx";
import Button from "../../components/Button.jsx";
import EmptyState from "../../components/EmptyState.jsx";
import { Loading } from "../../components/Spinner.jsx";
import StatusBadge from "../../components/StatusBadge.jsx";
import { api } from "../../api.js";
import { formatDate } from "../../utils/format.js";
import useLoad from "../../utils/useLoad.js";

export default function ApplicationsList({ jobId }) {
  const { data: rows, error, loading, reload } = useLoad(() => api.jobApplications(jobId), [jobId]);
  const [actionError, setActionError] = useState(null);
  const [reparsing, setReparsing] = useState(null);

  // Parsing runs in the background; keep refreshing while any application is pending.
  const pending = rows?.some(
    (r) => r.parse_status === "pending" || ["pending", "running"].includes(r.assessment_status)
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
                <th scope="col">Assessment</th>
                <th scope="col">Fit</th>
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
                    {row.parse_error && <div className="muted">{row.parse_error}</div>}
                  </td>
                  <td>
                    {row.assessment_status ? (
                      <StatusBadge status={row.assessment_status} />
                    ) : (
                      <span className="muted">–</span>
                    )}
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
