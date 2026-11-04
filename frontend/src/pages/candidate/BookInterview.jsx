import { useState } from "react";
import Alert from "../../components/Alert.jsx";
import Button from "../../components/Button.jsx";
import { Loading } from "../../components/Spinner.jsx";
import { api } from "../../api.js";
import useLoad from "../../utils/useLoad.js";
import { browserZone, byDay, formatClock, formatRange, zoneLabel } from "../../utils/time.js";

// Open slots of the invited stage, by day, in the candidate's own time zone. `onChoose` books
// (or moves to) the chosen slot; a slot someone else just took gives a 409, and the list reloads.
export function SlotPicker({ token, interview, zone, actionLabel, onChoose, onCancel }) {
  const { data, error, loading, reload } = useLoad(
    () => api.candidateSlots(token, interview.invitation_id),
    [token, interview.invitation_id]
  );
  const [chosen, setChosen] = useState(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState(null);

  async function confirm() {
    setBusy(true);
    setProblem(null);
    try {
      await onChoose(chosen);
    } catch (err) {
      setProblem(err.message);
      if (err.status === 409) {
        setChosen(null);
        reload();
      }
    } finally {
      setBusy(false);
    }
  }

  if (loading && !data) return <Loading />;
  if (error && !data) return <Alert variant="error">{error.message}</Alert>;
  const groups = byDay(data.slots, zone);
  return (
    <div className="stack slot-picker">
      <p className="muted">
        Times are shown in your time zone, <strong>{zoneLabel(zone)}</strong>. Each interview takes{" "}
        {interview.duration_minutes} minutes.
      </p>
      {problem && <Alert variant="error">{problem}</Alert>}
      {groups.length === 0 ? (
        <p>There are no open times in the next {data.horizon_days} days. Please check again later.</p>
      ) : (
        <fieldset>
          <legend>Choose a time</legend>
          {groups.map((group) => (
            <div key={group.day} className="slot-day">
              <h4>{group.day}</h4>
              <div className="slot-grid">
                {group.slots.map((slot) => (
                  <label key={slot.id} className={`slot ${chosen === slot.id ? "slot--on" : ""}`.trim()}>
                    <input
                      type="radio"
                      name={`slot-${interview.invitation_id}`}
                      value={slot.id}
                      checked={chosen === slot.id}
                      onChange={() => setChosen(slot.id)}
                    />
                    {formatClock(slot.starts_at, zone)}–{formatClock(slot.ends_at, zone)}
                  </label>
                ))}
              </div>
            </div>
          ))}
        </fieldset>
      )}
      <div className="btn-row">
        <Button disabled={!chosen} busy={busy} onClick={confirm}>
          {actionLabel}
        </Button>
        {onCancel && (
          <Button variant="secondary" onClick={onCancel}>
            Keep my current time
          </Button>
        )}
      </div>
    </div>
  );
}

function Booked({ token, interview, zone, onChanged }) {
  const { booking } = interview;
  const [mode, setMode] = useState(null); // "reschedule" | "cancel"
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState(null);

  async function cancel() {
    setBusy(true);
    setProblem(null);
    try {
      await api.candidateCancel(token, booking.id);
      onChanged("Your interview is cancelled.");
    } catch (err) {
      setProblem(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="stack">
      <p>
        Your interview: <strong>{formatRange(booking.starts_at, booking.ends_at, zone)}</strong>
      </p>
      <div className="btn-row">
        <a className="btn btn--secondary btn--small" href={api.candidateIcsUrl(token, booking.id)} download>
          Add to calendar (.ics)
        </a>
        {booking.can_change && interview.reschedules_left > 0 && mode === null && (
          <Button variant="secondary" small onClick={() => setMode("reschedule")}>
            Reschedule
          </Button>
        )}
        {booking.can_change && mode === null && (
          <Button variant="danger" small onClick={() => setMode("cancel")}>
            Cancel interview
          </Button>
        )}
      </div>
      {!booking.can_change && (
        <p className="muted">Changes are possible up to 12 hours before the interview. Please contact the recruiter.</p>
      )}
      {booking.can_change && interview.reschedules_left === 0 && (
        <p className="muted">You have already rescheduled once; you can still cancel up to 12 hours before.</p>
      )}
      {problem && <Alert variant="error">{problem}</Alert>}
      {mode === "cancel" && (
        <div className="card stack" role="group" aria-label="Cancel the interview">
          <p>Cancel this interview? You can book a new time afterwards if times are open.</p>
          <div className="btn-row">
            <Button variant="danger" busy={busy} onClick={cancel}>
              Yes, cancel it
            </Button>
            <Button variant="secondary" onClick={() => setMode(null)}>
              No, keep it
            </Button>
          </div>
        </div>
      )}
      {mode === "reschedule" && (
        <SlotPicker
          token={token}
          interview={interview}
          zone={zone}
          actionLabel="Move my interview here"
          onCancel={() => setMode(null)}
          onChoose={async (slotId) => {
            await api.candidateReschedule(token, booking.id, slotId);
            onChanged("Your interview has been moved. You can reschedule only once.");
          }}
        />
      )}
    </div>
  );
}

export default function BookInterview({ token, interviews, onChanged, zone = browserZone() }) {
  const [notice, setNotice] = useState(null);
  if (!interviews?.length) return null;
  const changed = (text) => {
    setNotice(text);
    onChanged?.();
  };
  return (
    <section className="card stack" aria-labelledby="book-heading">
      <h2 id="book-heading">
        {interviews.some((i) => !i.booking) ? "Book your interview" : "Your interview"}
      </h2>
      {notice && <Alert variant="success">{notice}</Alert>}
      {interviews.map((interview) => (
        <div key={interview.invitation_id} className="stack interview-invite">
          <h3>
            {interview.stage} <span className="muted">· {interview.duration_minutes} minutes</span>
          </h3>
          {interview.booking ? (
            <Booked token={token} interview={interview} zone={zone} onChanged={changed} />
          ) : (
            <SlotPicker
              token={token}
              interview={interview}
              zone={zone}
              actionLabel="Book this time"
              onChoose={async (slotId) => {
                await api.book(token, interview.invitation_id, slotId);
                changed("Your interview is booked. You can add it to your calendar below.");
              }}
            />
          )}
        </div>
      ))}
    </section>
  );
}
