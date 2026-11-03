import { Link, useParams } from "react-router-dom";
import Alert from "../../components/Alert.jsx";
import Button from "../../components/Button.jsx";
import { Loading } from "../../components/Spinner.jsx";
import { api } from "../../api.js";
import useLoad from "../../utils/useLoad.js";
import { JobMeta } from "./CareersList.jsx";

export default function JobDetail() {
  const { jobId } = useParams();
  const { data: job, error, loading } = useLoad(() => api.publicJob(jobId), [jobId]);

  if (loading) return <Loading />;
  if (error)
    return (
      <>
        <Alert variant="error">
          {error.status === 404 ? "This position is not open for applications." : error.message}
        </Alert>
        <Link to="/careers">Back to open positions</Link>
      </>
    );

  return (
    <article>
      <p>
        <Link to="/careers">← All positions</Link>
      </p>
      <div className="page-head">
        <h1>{job.title}</h1>
        <Button to={`/careers/${job.id}/apply`}>Apply</Button>
      </div>
      <JobMeta job={job} />
      <div className="prose">{job.description}</div>

      <section className="section" aria-labelledby="assessed">
        <h2 id="assessed">How you will be assessed</h2>
        {job.assessment_criteria.length === 0 ? (
          <p className="muted">No criteria are published for this role.</p>
        ) : (
          <>
            <p className="muted prose">
              Your application is assessed against these criteria. Criteria marked required are the
              ones we expect every successful candidate to show evidence of.
            </p>
            <ul className="criteria">
              {job.assessment_criteria.map((c) => (
                <li key={c.name} className={c.must_have ? "required" : undefined}>
                  <strong>
                    {c.name}{" "}
                    {c.must_have ? <span className="badge badge--info">Required</span> : null}
                  </strong>
                  {c.description}
                </li>
              ))}
            </ul>
          </>
        )}
      </section>

      <p className="section">
        <Button to={`/careers/${job.id}/apply`}>Apply for this role</Button>
      </p>
    </article>
  );
}
