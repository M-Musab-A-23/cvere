import { Link, useParams } from "react-router-dom";
import { Icon } from "../../../components/ui/Icon.tsx";
import Alert from "../../../components/Alert.jsx";
import { Loading } from "../../../components/Spinner.jsx";
import { api } from "../../../api.js";
import useLoad from "../../../utils/useLoad.js";
import { formatRange } from "../../../utils/time.js";
import { RECOMMENDATION_LABELS } from "../candidate/InterviewsTab.jsx";
import KitView from "./KitView.jsx";
import ScorecardForm from "./ScorecardForm.jsx";

// The other interviewers' scorecards: shown only once this interviewer's own is submitted.
function OtherScorecards({ bookingId, dimensions, visible, refreshKey }) {
  const { data, error } = useLoad(
    () => (visible ? api.bookingScorecards(bookingId) : Promise.resolve(null)),
    [bookingId, visible, refreshKey]
  );
  if (!visible)
    return (
      <p className="muted" role="note">
        The other interviewers' scorecards stay hidden until you submit your own.
      </p>
    );
  if (error) return <Alert variant="error">{error.message}</Alert>;
  if (!data) return <Loading />;
  const names = Object.fromEntries(dimensions.map((d) => [d.key, d.name]));
  return (
    <section className="stack" aria-labelledby="others-heading">
      <h2 id="others-heading">Submitted scorecards</h2>
      {data.map((c) => (
        <article key={c.id} className="card">
          <h3>
            {c.interviewer} <span className="muted">· {RECOMMENDATION_LABELS[c.recommendation]}</span>
          </h3>
          <ul>
            {Object.entries(c.ratings).map(([key, r]) => (
              <li key={key}>
                {names[key] ?? key}: {r.level ?? "not assessed"}
                {r.notes ? ` · ${r.notes}` : ""}
              </li>
            ))}
          </ul>
          {c.summary && <p>{c.summary}</p>}
        </article>
      ))}
    </section>
  );
}

export default function InterviewPage() {
  const { bookingId } = useParams();
  const { data, error, loading, reload } = useLoad(() => api.interview(bookingId), [bookingId]);
  if (loading && !data) return <Loading />;
  if (error && !data) return <Alert variant="error">{error.message}</Alert>;
  const { booking, stage, kit, dimensions } = data;
  return (
    <div className="stack">
      <p>
        <Link to="/recruiter/interviews" className="link-icon">
          <Icon name="arrow-left" />
          My interviews
        </Link>
      </p>
      <div className="page-head">
        <div>
          <h1>
            {data.label} · {stage.name}
          </h1>
          <p className="muted">
            {data.job_title} · {formatRange(booking.starts_at, booking.ends_at, data.time_zone)} · {stage.duration_minutes} minutes
          </p>
        </div>
        <div className="btn-row">
          <a className="btn btn--secondary btn--small" href={api.bookingIcsUrl(booking.id)} download>
            Calendar file
          </a>
        </div>
      </div>
      <p className="muted">The candidate appears by reference only. Their identity and CV are not shown to interviewers.</p>
      <div className="interview-layout">
        <section className="card stack" aria-labelledby="kit-heading">
          <h2 id="kit-heading">Interview kit</h2>
          {kit ? (
            <KitView
              kit={kit}
              onSave={data.on_panel ? (dims) => api.saveKit(kit.id, dims).then(reload) : undefined}
            />
          ) : (
            <p className="muted">
              {data.kit_status === "generating" ? "The kit is being prepared." : "No kit for this interview yet."}
            </p>
          )}
        </section>
        <div className="stack">
          {data.on_panel ? (
            <section className="card">
              <ScorecardForm
                key={data.scorecard?.status ?? "new"}
                bookingId={booking.id}
                dimensions={dimensions}
                saved={data.scorecard}
                kitId={kit?.id}
                onSubmitted={reload}
              />
            </section>
          ) : (
            <Alert variant="info">You are not on this interview's panel, so there is no scorecard for you.</Alert>
          )}
          <OtherScorecards
            bookingId={booking.id}
            dimensions={dimensions}
            visible={data.others_visible}
            refreshKey={data.scorecard?.status}
          />
        </div>
      </div>
    </div>
  );
}
