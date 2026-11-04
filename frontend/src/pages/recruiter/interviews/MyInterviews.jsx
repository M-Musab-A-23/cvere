import { Link } from "react-router-dom";
import Alert from "../../../components/Alert.jsx";
import { Loading } from "../../../components/Spinner.jsx";
import { api } from "../../../api.js";
import useLoad from "../../../utils/useLoad.js";
import { formatRange } from "../../../utils/time.js";
import Availability from "./Availability.jsx";

const SCORECARD_LABELS = { draft: "Scorecard draft", submitted: "Scorecard submitted" };

function Row({ row, zone }) {
  return (
    <li className="interview-row">
      <div className="row-between">
        <div>
          <Link to={`/recruiter/interviews/${row.id}`} className="interview-row__title">
            {row.label} · {row.stage}
          </Link>
          <div className="muted">
            {row.job_title} · {formatRange(row.starts_at, row.ends_at, zone)}
          </div>
        </div>
        <div className="badge-row">
          <span className={`badge ${row.kit_ready ? "badge--ok" : ""}`.trim()}>{row.kit_ready ? "Kit ready" : "Kit not ready"}</span>
          <span className={`badge ${row.scorecard_status === "submitted" ? "badge--ok" : "badge--warn"}`}>
            {SCORECARD_LABELS[row.scorecard_status] ?? "No scorecard yet"}
          </span>
        </div>
      </div>
      <p className="interview-row__links">
        <Link to={`/recruiter/interviews/${row.id}`}>Kit and scorecard</Link>
        {" · "}
        <a href={api.bookingIcsUrl(row.id)} download>
          Calendar file
        </a>
      </p>
    </li>
  );
}

function Group({ title, rows, zone, empty }) {
  return (
    <section className="card stack" aria-labelledby={`group-${title}`}>
      <h2 id={`group-${title}`}>
        {title} <span className="badge">{rows.length}</span>
      </h2>
      {rows.length === 0 ? (
        <p className="muted">{empty}</p>
      ) : (
        <ul className="plain-list">
          {rows.map((r) => (
            <Row key={r.id} row={r} zone={zone} />
          ))}
        </ul>
      )}
    </section>
  );
}

export default function MyInterviews() {
  const { data, error, loading } = useLoad(() => api.myInterviews(), []);
  if (loading && !data) return <Loading />;
  if (error && !data) return <Alert variant="error">{error.message}</Alert>;
  const zone = data.time_zone;
  return (
    <div className="stack">
      <div className="page-head">
        <h1>My interviews</h1>
      </div>
      <p className="muted">Times in {zone}. Candidates appear by reference only.</p>
      <Group title="Today" rows={data.today} zone={zone} empty="No interviews today." />
      <Group title="Upcoming" rows={data.upcoming} zone={zone} empty="No upcoming interviews." />
      <Group title="Past" rows={data.past} zone={zone} empty="No past interviews." />
      <Availability />
    </div>
  );
}
