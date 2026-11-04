import { Link } from "react-router-dom";
import Alert from "../../components/Alert.jsx";
import Button from "../../components/Button.jsx";
import EmptyState from "../../components/EmptyState.jsx";
import { Loading } from "../../components/Spinner.jsx";
import StatusBadge from "../../components/StatusBadge.jsx";
import { api } from "../../api.js";
import { STAFF, useAuth } from "../../auth/AuthContext.jsx";
import { formatDate } from "../../utils/format.js";
import useLoad from "../../utils/useLoad.js";

export default function JobsList() {
  const { user } = useAuth();
  const { data: jobs, error, loading } = useLoad(() => api.jobs(), []);
  return (
    <>
      <div className="page-head">
        <h1>Jobs</h1>
        {STAFF.includes(user.role) && <Button to="/recruiter/jobs/new">New job</Button>}
      </div>
      {error && <Alert variant="error">{error.message}</Alert>}
      {loading && <Loading />}
      {jobs && jobs.length === 0 && (
        <EmptyState title="No jobs yet">Create your first job to get started.</EmptyState>
      )}
      {jobs && jobs.length > 0 && (
        <div className="table-wrap">
          <table className="data">
            <thead>
              <tr>
                <th scope="col">Title</th>
                <th scope="col">Status</th>
                <th scope="col">Applications</th>
                <th scope="col">Created</th>
              </tr>
            </thead>
            <tbody>
              {jobs.map((job) => (
                <tr key={job.id}>
                  <td>
                    <Link to={`/recruiter/jobs/${job.id}`}>{job.title}</Link>
                  </td>
                  <td>
                    <StatusBadge status={job.status} />
                  </td>
                  <td>{job.application_count}</td>
                  <td>{formatDate(job.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
