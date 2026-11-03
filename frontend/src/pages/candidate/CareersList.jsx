import { Link } from "react-router-dom";
import Alert from "../../components/Alert.jsx";
import EmptyState from "../../components/EmptyState.jsx";
import { Loading } from "../../components/Spinner.jsx";
import { api } from "../../api.js";
import { EMPLOYMENT_TYPES, formatDate } from "../../utils/format.js";
import useLoad from "../../utils/useLoad.js";

export function JobMeta({ job }) {
  return (
    <ul className="meta">
      {job.department && <li>{job.department}</li>}
      {job.location && <li>{job.location}</li>}
      <li>{EMPLOYMENT_TYPES[job.employment_type] ?? job.employment_type}</li>
      {job.closes_at && <li>Closes {formatDate(job.closes_at)}</li>}
    </ul>
  );
}

export default function CareersList() {
  const { data: jobs, error, loading } = useLoad(() => api.publicJobs(), []);
  return (
    <>
      <h1>Open positions</h1>
      <p className="muted prose">
        Every role lists what you will be assessed on, so you know what matters before you apply.
      </p>
      {error && <Alert variant="error">{error.message}</Alert>}
      {loading && <Loading>Loading positions…</Loading>}
      {jobs && jobs.length === 0 && (
        <EmptyState title="No open positions right now">
          Please check back soon.
        </EmptyState>
      )}
      {jobs && jobs.length > 0 && (
        <ul className="card-list">
          {jobs.map((job) => (
            <li key={job.id} className="card job-card">
              <h2>
                <Link to={`/careers/${job.id}`}>{job.title}</Link>
              </h2>
              <JobMeta job={job} />
              <p className="prose">{job.summary}{job.summary.length >= 200 ? "…" : ""}</p>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
