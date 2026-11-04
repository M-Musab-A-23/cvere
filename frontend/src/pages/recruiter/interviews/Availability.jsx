import { useState } from "react";
import Alert from "../../../components/Alert.jsx";
import Button from "../../../components/Button.jsx";
import Field, { Checkbox } from "../../../components/Field.jsx";
import { Loading } from "../../../components/Spinner.jsx";
import { api } from "../../../api.js";
import { useAuth } from "../../../auth/AuthContext.jsx";
import useLoad from "../../../utils/useLoad.js";
import { DEFAULT_ZONE, browserZone, formatRange } from "../../../utils/time.js";

// The stages this user sits on, across the jobs they can see.
async function myStages(userId) {
  const jobs = await api.jobs();
  const plans = await Promise.all(jobs.map((j) => api.interviewPlan(j.id).catch(() => null)));
  return plans.flatMap((plan, i) =>
    (plan?.stages ?? [])
      .filter((s) => s.interviewers.some((u) => u.id === userId))
      .map((s) => ({ ...s, job_title: jobs[i].title }))
  );
}

export function SlotForm({ stages, onPublished }) {
  const zones = [...new Set([DEFAULT_ZONE, browserZone()])];
  const [form, setForm] = useState({
    stage_id: stages[0]?.id ?? "",
    date: "",
    start: "10:00",
    end: "11:00",
    time_zone: DEFAULT_ZONE,
    split: false,
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const set = (patch) => setForm((f) => ({ ...f, ...patch }));

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const made = await api.publishSlots({
        stage_id: Number(form.stage_id),
        start: `${form.date}T${form.start}`,
        end: `${form.date}T${form.end}`,
        time_zone: form.time_zone,
        split: form.split,
      });
      onPublished(made.length);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="stack" onSubmit={submit} aria-label="Publish availability">
      <div className="two-fields">
        <Field label="Interview stage" as="select" value={form.stage_id} onChange={(e) => set({ stage_id: e.target.value })}>
          {stages.map((s) => (
            <option key={s.id} value={s.id}>
              {s.job_title}: {s.name} ({s.duration_minutes} min)
            </option>
          ))}
        </Field>
        <Field label="Time zone" as="select" value={form.time_zone} onChange={(e) => set({ time_zone: e.target.value })}>
          {zones.map((z) => (
            <option key={z}>{z}</option>
          ))}
        </Field>
      </div>
      <div className="three-fields">
        <Field label="Date" type="date" value={form.date} onChange={(e) => set({ date: e.target.value })} required />
        <Field label="From" type="time" value={form.start} onChange={(e) => set({ start: e.target.value })} required />
        <Field label="To" type="time" value={form.end} onChange={(e) => set({ end: e.target.value })} required />
      </div>
      <Checkbox
        label="Cut this window into back-to-back slots of the stage's length"
        checked={form.split}
        onChange={(e) => set({ split: e.target.checked })}
      />
      {error && <Alert variant="error">{error}</Alert>}
      <div>
        <Button type="submit" busy={busy} disabled={!form.stage_id || !form.date}>
          Publish
        </Button>
      </div>
    </form>
  );
}

export default function Availability() {
  const { user } = useAuth();
  const stages = useLoad(() => myStages(user.id), [user.id]);
  const slots = useLoad(() => api.slots(), []);
  const [notice, setNotice] = useState(null);
  const [error, setError] = useState(null);

  async function remove(slot) {
    setError(null);
    try {
      await api.deleteSlot(slot.id);
      slots.reload();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <section className="card stack" aria-labelledby="availability-heading">
      <h2 id="availability-heading">My availability</h2>
      <p className="muted">
        Candidates book these times themselves. Times are stored in UTC and shown here in {DEFAULT_ZONE}.
      </p>
      {notice && <Alert variant="success">{notice}</Alert>}
      {error && <Alert variant="error">{error}</Alert>}
      {stages.loading && !stages.data ? (
        <Loading />
      ) : stages.data?.length ? (
        <SlotForm
          stages={stages.data}
          onPublished={(n) => {
            setNotice(`${n} ${n === 1 ? "slot" : "slots"} published.`);
            slots.reload();
          }}
        />
      ) : (
        <p className="muted">You do not sit on any interview stage yet.</p>
      )}
      <h3>Upcoming slots</h3>
      {slots.data?.slots?.length ? (
        <ul className="plain-list">
          {slots.data.slots.map((s) => (
            <li key={s.id} className="row-between">
              <span>
                {formatRange(s.starts_at, s.ends_at, DEFAULT_ZONE)} · {s.job_title}: {s.stage}
              </span>
              {s.booking ? (
                <span className="badge badge--ok">Booked: {s.booking.label}</span>
              ) : (
                <Button variant="secondary" small onClick={() => remove(s)} aria-label={`Remove the slot ${formatRange(s.starts_at, s.ends_at, DEFAULT_ZONE)}`}>
                  Remove
                </Button>
              )}
            </li>
          ))}
        </ul>
      ) : (
        <p className="muted">No upcoming slots.</p>
      )}
    </section>
  );
}
