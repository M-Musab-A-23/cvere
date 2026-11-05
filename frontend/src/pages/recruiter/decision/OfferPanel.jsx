import { useState } from "react";
import Alert from "../../../components/Alert.jsx";
import Button from "../../../components/Button.jsx";
import { Loading } from "../../../components/Spinner.jsx";
import Field from "../../../components/Field.jsx";
import { api } from "../../../api.js";
import { formatDate, formatDateTime } from "../../../utils/format.js";
import useLoad from "../../../utils/useLoad.js";

const OFFER_STATUS = { sent: "Sent", accepted: "Accepted", declined: "Declined", withdrawn: "Withdrawn", expired: "Expired" };
const TONES = { sent: "info", accepted: "ok", declined: "warn", withdrawn: "warn", expired: "warn" };

function CopyMessage({ message, link }) {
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
    <div className="stack" aria-label="Offer message">
      <p className="muted">Nothing is emailed. Copy this message and send it to the candidate yourself.</p>
      <textarea readOnly rows={8} value={message} aria-label="Message to the candidate" />
      <div className="btn-row">
        <Button small variant="secondary" onClick={copy}>
          {copied ? "Copied" : "Copy message"}
        </Button>
        <a href={link}>Open the candidate&apos;s status page</a>
      </div>
    </div>
  );
}

function SendForm({ applicationId, defaults, onSent }) {
  const [form, setForm] = useState({
    start_date: "",
    employment_type: (defaults.employment_type ?? "").replace("_", " "),
    location: defaults.location ?? "",
    compensation_text: "",
    response_days: defaults.response_days ?? 7,
  });
  const [busy, setBusy] = useState(null);
  const [error, setError] = useState(null);
  const [preview, setPreview] = useState(null);
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }));
  const details = () => ({ ...form, response_days: Number(form.response_days) });

  async function showPreview() {
    setBusy("preview");
    setError(null);
    try {
      setPreview(await api.previewOffer(applicationId, details()));
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(null);
    }
  }
  async function send() {
    setBusy("send");
    setError(null);
    try {
      onSent(await api.sendOffer(applicationId, details()));
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(null);
    }
  }

  return (
    <form className="stack" onSubmit={(e) => e.preventDefault()} aria-label="Offer details">
      <div className="two-fields">
        <Field label="Start date" type="date" required value={form.start_date} onChange={set("start_date")} />
        <Field label="Employment type" value={form.employment_type} onChange={set("employment_type")} />
      </div>
      <div className="two-fields">
        <Field label="Location" value={form.location} onChange={set("location")} optional />
        <Field
          label="Days to respond"
          type="number"
          min={1}
          max={60}
          value={form.response_days}
          onChange={set("response_days")}
        />
      </div>
      <Field
        label="Compensation"
        as="textarea"
        rows={2}
        optional
        value={form.compensation_text}
        onChange={set("compensation_text")}
        hint="Free text, printed in the letter as written."
      />
      {error && <Alert variant="error">{error}</Alert>}
      <div className="btn-row">
        <Button variant="secondary" busy={busy === "preview"} disabled={!form.start_date} onClick={showPreview}>
          Preview the letter
        </Button>
        <Button busy={busy === "send"} disabled={!form.start_date || !preview} onClick={send}>
          Send the offer
        </Button>
      </div>
      {!preview && <p className="muted">Preview the letter before you send it.</p>}
      {preview && (
        <iframe title="Offer letter preview" src={preview} className="pdf-preview" />
      )}
    </form>
  );
}

function Withdraw({ offer, onDone }) {
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  async function submit() {
    setBusy(true);
    setError(null);
    try {
      await api.withdrawOffer(offer.id, reason);
      onDone();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }
  if (!open)
    return (
      <Button variant="secondary" small onClick={() => setOpen(true)}>
        Withdraw the offer
      </Button>
    );
  return (
    <div className="stack" role="group" aria-label="Withdraw the offer">
      <Field
        label="Reason for withdrawing"
        as="textarea"
        rows={2}
        value={reason}
        onChange={(e) => setReason(e.target.value)}
        hint="At least 10 characters. The candidate is not shown the reason."
      />
      {error && <Alert variant="error">{error}</Alert>}
      <div className="btn-row">
        <Button variant="danger" small busy={busy} disabled={reason.trim().length < 10} onClick={submit}>
          Withdraw
        </Button>
        <Button variant="secondary" small onClick={() => setOpen(false)}>
          Cancel
        </Button>
      </div>
    </div>
  );
}

// The offer of an approved offer decision: write it, preview the letter, send it, follow it up.
export default function OfferPanel({ applicationId, onChange }) {
  const { data, error, loading, reload } = useLoad(() => api.offer(applicationId), [applicationId]);
  const [sent, setSent] = useState(null);
  const [message, setMessage] = useState(null);
  const [problem, setProblem] = useState(null);

  if (loading && !data) return <Loading />;
  if (error && !data) return <Alert variant="error">{error.message}</Alert>;
  const offer = data.offer;
  const done = () => {
    reload();
    onChange?.();
  };

  async function newMessage() {
    setProblem(null);
    try {
      setMessage(await api.offerMessage(offer.id));
    } catch (err) {
      setProblem(err.message);
    }
  }

  return (
    <section className="card stack" aria-label="Offer">
      <h3>Offer</h3>
      {data.can_send && !sent && (
        <SendForm
          applicationId={applicationId}
          defaults={data.defaults}
          onSent={(result) => {
            setSent(result);
            done();
          }}
        />
      )}
      {sent && <CopyMessage message={sent.message} link={sent.link} />}
      {offer && (
        <div className="stack">
          <p>
            <span className={`badge badge--${TONES[offer.status]}`}>{OFFER_STATUS[offer.status]}</span>{" "}
            {offer.job_title}, starting {formatDate(offer.start_date)}. Reply by {formatDateTime(offer.response_deadline)}.
          </p>
          {offer.status === "declined" && (
            <p className="muted">Reason given: {offer.decline_reason ?? "none"}.</p>
          )}
          {offer.status === "withdrawn" && <p className="muted">Withdrawn by {offer.withdrawn_by}: {offer.withdraw_reason}</p>}
          {offer.status === "expired" && <p className="muted">The deadline passed without an answer.</p>}
          <p>
            <a href={api.offerLetterUrl(offer.id)} target="_blank" rel="noreferrer">
              Open the letter (PDF)
            </a>
          </p>
          {offer.status === "sent" && !sent && (
            <div className="btn-row">
              <Button small variant="secondary" onClick={newMessage}>
                Copy the message again
              </Button>
              <Withdraw offer={offer} onDone={done} />
            </div>
          )}
          {problem && <Alert variant="error">{problem}</Alert>}
          {message && <CopyMessage message={message.message} link={message.link} />}
        </div>
      )}
      {!offer && !data.can_send && <p className="muted">There is no offer to send.</p>}
    </section>
  );
}
