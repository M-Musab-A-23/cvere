import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import Alert from "../../../components/Alert.jsx";
import Button from "../../../components/Button.jsx";
import Field from "../../../components/Field.jsx";
import { Loading } from "../../../components/Spinner.jsx";
import { api } from "../../../api.js";
import useLoad from "../../../utils/useLoad.js";
import { DEFAULT_ZONE, formatRange } from "../../../utils/time.js";
import KitView from "../interviews/KitView.jsx";

const MIN_REASON = 10;
const INVITABLE = ["shortlisted", "interview_scheduled", "interviewed"];
export const RECOMMENDATION_LABELS = {
  strong_no: "Strong no",
  no: "No",
  yes: "Yes",
  strong_yes: "Strong yes",
};
const RECOMMENDATION_TONES = { strong_no: "danger", no: "warn", yes: "ok", strong_yes: "ok" };

function Message({ message, link }) {
  const [copied, setCopied] = useState(false);
  async function copy() {
    try {
      await navigator.clipboard.writeText(message);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  }
  return (
    <div className="stack invitation-message">
      <Alert variant="info">
        Copy this message and send it to the candidate. Nothing is emailed. The link is shown only now; asking for the
        message again makes a new link.
      </Alert>
      <label>
        Invitation message
        <textarea readOnly rows={9} value={message} onFocus={(e) => e.target.select()} />
      </label>
      <div className="btn-row">
        <Button small onClick={copy}>
          {copied ? "Copied" : "Copy message"}
        </Button>
        <span className="muted">{link}</span>
      </div>
    </div>
  );
}

function ChangeBooking({ booking, onDone }) {
  const [mode, setMode] = useState(null);
  const [reason, setReason] = useState("");
  const [slot, setSlot] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const { data: slots } = useLoad(
    () => (mode === "reschedule" ? api.slots({ stage_id: booking.stage_id }) : Promise.resolve(null)),
    [mode, booking.stage_id]
  );
  const open = (slots?.slots ?? []).filter((s) => !s.booking);
  const reasonOk = reason.trim().length >= MIN_REASON;

  async function run() {
    setBusy(true);
    setError(null);
    try {
      if (mode === "cancel") await api.cancelBooking(booking.id, reason.trim());
      else await api.rescheduleBooking(booking.id, Number(slot), reason.trim());
      setMode(null);
      onDone();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  if (!mode)
    return (
      <div className="btn-row">
        <Button variant="secondary" small onClick={() => setMode("reschedule")}>
          Reschedule
        </Button>
        <Button variant="danger" small onClick={() => setMode("cancel")}>
          Cancel interview
        </Button>
      </div>
    );
  return (
    <div className="card stack" role="group" aria-label={mode === "cancel" ? "Cancel the interview" : "Reschedule the interview"}>
      {mode === "reschedule" && (
        <label>
          New time
          <select value={slot} onChange={(e) => setSlot(e.target.value)}>
            <option value="">Choose an open slot…</option>
            {open.map((s) => (
              <option key={s.id} value={s.id}>
                {formatRange(s.starts_at, s.ends_at, DEFAULT_ZONE)} · {s.interviewer}
              </option>
            ))}
          </select>
        </label>
      )}
      <Field
        label="Reason"
        as="textarea"
        rows={2}
        value={reason}
        onChange={(e) => setReason(e.target.value)}
        hint={`At least ${MIN_REASON} characters. Recorded in the audit log.`}
      />
      {error && <Alert variant="error">{error}</Alert>}
      <div className="btn-row">
        <Button
          variant={mode === "cancel" ? "danger" : "primary"}
          busy={busy}
          disabled={!reasonOk || (mode === "reschedule" && !slot)}
          onClick={run}
        >
          {mode === "cancel" ? "Cancel the interview" : "Move the interview"}
        </Button>
        <Button variant="secondary" onClick={() => setMode(null)}>
          Back
        </Button>
      </div>
    </div>
  );
}

function StageCard({ applicationId, entry, booking, staff, canInvite, onChange }) {
  const { stage, invitation, kit } = entry;
  const [message, setMessage] = useState(null);
  const [busy, setBusy] = useState(null);
  const [error, setError] = useState(null);

  async function run(name, fn) {
    setBusy(name);
    setError(null);
    try {
      await fn();
      onChange();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(null);
    }
  }

  return (
    <section className="card stack" aria-labelledby={`stage-${stage.id}`}>
      <div className="row-between">
        <h3 id={`stage-${stage.id}`}>
          {stage.position}. {stage.name} <span className="muted">· {stage.duration_minutes} min</span>
        </h3>
        <span className="muted">{stage.interviewers.map((u) => u.full_name).join(", ")}</span>
      </div>
      {error && <Alert variant="error">{error}</Alert>}
      {!invitation ? (
        staff && (
          <div className="btn-row">
            <Button
              small
              disabled={!canInvite}
              title={canInvite ? undefined : "Only a shortlisted candidate can be invited"}
              busy={busy === "invite"}
              onClick={() =>
                run("invite", async () => {
                  const out = await api.invite(applicationId, stage.id);
                  setMessage(out);
                })
              }
            >
              Invite to this stage
            </Button>
            <span className="muted">Inviting prepares the interview kit and gives you a message to send.</span>
          </div>
        )
      ) : (
        <>
          <p className="muted">
            Invited by {invitation.invited_by}
            {booking ? "" : " · not booked yet"}
          </p>
          {booking && (
            <div className="stack">
              <p>
                Booked: <strong>{formatRange(booking.starts_at, booking.ends_at, DEFAULT_ZONE)}</strong>{" "}
                <Link to={`/recruiter/interviews/${booking.id}`}>Open the interview page</Link>
              </p>
              {staff && <ChangeBooking booking={booking} onDone={onChange} />}
            </div>
          )}
          {staff && !message && (
            <div>
              <Button
                variant="secondary"
                small
                busy={busy === "message"}
                onClick={() => run("message", async () => setMessage(await api.invitationMessage(invitation.id)))}
              >
                Copy invitation message
              </Button>
            </div>
          )}
        </>
      )}
      {message && <Message message={message.message} link={message.link} />}
      {kit && (
        <div className="stack">
          <div className="row-between">
            <h4>Interview kit</h4>
            {staff && kit.status !== "generating" && (
              <Button
                variant="secondary"
                small
                busy={busy === "regenerate"}
                onClick={() => run("regenerate", () => api.regenerateKit(applicationId, stage.id))}
              >
                Regenerate
              </Button>
            )}
          </div>
          <KitView kit={kit} onSave={(dims) => api.saveKit(kit.id, dims).then(onChange)} />
        </div>
      )}
    </section>
  );
}

// Interview levels beside the CV-based level, per dimension. Nothing here changes the assessment.
export function InterviewResults({ results }) {
  if (!results) return null;
  const people = [...new Set(results.recommendations.map((r) => `${r.interviewer} (${r.stage})`))];
  return (
    <section className="card stack" aria-labelledby="results-heading">
      <h3 id="results-heading">Interview results</h3>
      <p className="muted">{results.note}</p>
      {results.dimensions.length === 0 ? (
        <p className="muted">No scorecard has been submitted yet.</p>
      ) : (
        <div className="table-wrap">
          <table className="data results-table">
            <thead>
              <tr>
                <th scope="col">Dimension</th>
                <th scope="col">CV-based level</th>
                {people.map((p) => (
                  <th scope="col" key={p}>
                    {p}
                  </th>
                ))}
                <th scope="col">Interview mean</th>
                <th scope="col">Spread</th>
              </tr>
            </thead>
            <tbody>
              {results.dimensions.map((d) => {
                const byPerson = Object.fromEntries(
                  [...d.interview, ...d.not_assessed].map((i) => [`${i.interviewer} (${i.stage})`, i])
                );
                return (
                  <tr key={d.key} className={d.disagree ? "disagree" : undefined}>
                    <th scope="row">{d.name}</th>
                    <td>{d.cv_level ?? "No evidence"}</td>
                    {people.map((p) => (
                      <td key={p} title={byPerson[p]?.notes || undefined}>
                        {byPerson[p] ? byPerson[p].level ?? "Not assessed" : "–"}
                      </td>
                    ))}
                    <td>{d.mean ?? "–"}</td>
                    <td>
                      {d.spread}
                      {d.disagree && <span className="badge badge--warn"> Interviewers disagree</span>}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      {results.recommendations.length > 0 && (
        <div className="stack">
          <h4>Recommendations</h4>
          <ul className="plain-list">
            {results.recommendations.map((r) => (
              <li key={r.scorecard_id}>
                <strong>{r.interviewer}</strong> <span className="muted">({r.stage}, kit v{r.kit_version ?? "–"})</span>{" "}
                <span className={`badge badge--${RECOMMENDATION_TONES[r.recommendation]}`}>
                  {RECOMMENDATION_LABELS[r.recommendation]}
                </span>
                {r.lint_warnings?.length > 0 && <span className="badge badge--danger">Submitted despite a bias-check warning</span>}
                {r.summary && <p>{r.summary}</p>}
              </li>
            ))}
          </ul>
        </div>
      )}
      {results.pending.length > 0 && (
        <p className="muted">
          Waiting for: {results.pending.map((p) => `${p.interviewer} (${p.stage})`).join(", ")}
        </p>
      )}
    </section>
  );
}

export default function InterviewsTab({ applicationId, staff }) {
  const { data, error, loading, reload } = useLoad(
    () =>
      Promise.all([
        api.applicationInterviews(applicationId),
        staff ? api.interviewResults(applicationId) : Promise.resolve(null),
      ]),
    [applicationId, staff]
  );
  const generating = data?.[0]?.stages.some((s) => s.kit?.status === "generating");
  useEffect(() => {
    if (!generating) return undefined;
    const timer = setInterval(reload, 3000);
    return () => clearInterval(timer);
  }, [generating, reload]);

  if (loading && !data) return <Loading />;
  if (error && !data) return <Alert variant="error">{error.message}</Alert>;
  const [interviews, results] = data;
  const bookings = Object.fromEntries((results?.bookings ?? []).map((b) => [b.stage_id, b]));
  if (interviews.stages.length === 0)
    return (
      <p className="muted">
        {staff ? "This job has no interview plan yet. Define the stages on the job's Interviews tab." : "You sit on no interview stage for this candidate."}
      </p>
    );
  return (
    <div className="stack">
      {staff && <InterviewResults results={results} />}
      {interviews.stages.map((entry) => (
        <StageCard
          key={entry.stage.id}
          applicationId={applicationId}
          entry={entry}
          booking={bookings[entry.stage.id]}
          staff={staff}
          canInvite={INVITABLE.includes(interviews.stage)}
          onChange={reload}
        />
      ))}
    </div>
  );
}
