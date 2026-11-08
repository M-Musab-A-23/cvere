import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Icon } from "../../components/ui/Icon.tsx";
import Alert from "../../components/Alert.jsx";
import { api } from "../../api.js";
import JobForm from "./JobForm.jsx";

export default function NewJob() {
  const navigate = useNavigate();
  const [error, setError] = useState(null);

  async function create(payload) {
    setError(null);
    try {
      const job = await api.createJob(payload);
      navigate(`/recruiter/jobs/${job.id}`);
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div className="page--narrow" style={{ margin: "0 auto" }}>
      <p>
        <Link to="/recruiter/jobs" className="link-icon">
          <Icon name="arrow-left" />
          All jobs
        </Link>
      </p>
      <h1>New job</h1>
      <p className="muted">The job is saved as a draft. Generate and approve a rubric, then publish.</p>
      {error && <Alert variant="error">{error}</Alert>}
      <JobForm submitLabel="Save draft" onSubmit={create} />
    </div>
  );
}
