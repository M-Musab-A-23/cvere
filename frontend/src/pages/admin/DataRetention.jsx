import { useState } from "react";
import Alert from "../../components/Alert.jsx";
import Button from "../../components/Button.jsx";
import { Loading } from "../../components/Spinner.jsx";
import { api } from "../../api.js";
import { formatDate, formatDateTime } from "../../utils/format.js";
import useLoad from "../../utils/useLoad.js";

function yesNo(value) {
  return value ? "Yes" : "No";
}

function NextSweep({ next }) {
  if (next.pending === "running") return <p>A sweep is running now.</p>;
  if (next.pending === "queued") return <p>A sweep is queued and will start shortly.</p>;
  return (
    <p>
      Next sweep: <strong>{formatDateTime(next.at)}</strong>
      {next.last_run_at ? <> (last run {formatDateTime(next.last_run_at)})</> : <> (it has not run yet)</>}
    </p>
  );
}

function Preview({ preview }) {
  if (!preview) return <Loading />;
  const { applications, totals } = preview;
  return (
    <section className="card stack" aria-label="Dry-run preview">
      <h2>Dry-run preview</h2>
      <p className="muted">
        What a sweep now would remove, for jobs closed before {formatDate(preview.cutoff)}. Nothing is changed by this
        preview.
      </p>
      {applications.length === 0 ? (
        <p>Nothing is due for removal.</p>
      ) : (
        <>
          <p>
            {totals.applications} application{totals.applications === 1 ? "" : "s"}: {totals.cv_files} CV file
            {totals.cv_files === 1 ? "" : "s"}, {totals.offer_letters} offer letter
            {totals.offer_letters === 1 ? "" : "s"}, {totals.demographics} set
            {totals.demographics === 1 ? "" : "s"} of self-ID answers and {totals.notes} note
            {totals.notes === 1 ? "" : "s"}.
          </p>
          <div className="table-wrap">
            <table className="data">
              <thead>
                <tr>
                  <th scope="col">Reference</th>
                  <th scope="col">Job</th>
                  <th scope="col">Job closed</th>
                  <th scope="col">Stage</th>
                  <th scope="col">Personal fields</th>
                  <th scope="col">CV file</th>
                  <th scope="col">Offer letters</th>
                  <th scope="col">Self-ID answers</th>
                </tr>
              </thead>
              <tbody>
                {applications.map((item) => (
                  <tr key={item.application_id}>
                    <th scope="row">{item.reference}</th>
                    <td>{item.job_title}</td>
                    <td>{formatDate(item.job_closed_at)}</td>
                    <td>{item.stage}</td>
                    <td>{item.personal_fields.join(", ") || "–"}</td>
                    <td>{yesNo(item.cv_file)}</td>
                    <td>{item.offer_letters}</td>
                    <td>{yesNo(item.demographics)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}

function History({ history }) {
  return (
    <section className="card stack" aria-label="Sweep history">
      <h2>History</h2>
      {history.length === 0 ? (
        <p>No sweep has run yet.</p>
      ) : (
        <div className="table-wrap">
          <table className="data">
            <thead>
              <tr>
                <th scope="col">When</th>
                <th scope="col">By</th>
                <th scope="col">Kind</th>
                <th scope="col">Applications</th>
                <th scope="col">Files deleted</th>
              </tr>
            </thead>
            <tbody>
              {history.map((row) => (
                <tr key={row.id}>
                  <td>{formatDateTime(row.at)}</td>
                  <td>{row.actor_email ? `${row.actor} (${row.actor_email})` : row.actor}</td>
                  <td>{row.dry_run ? "Dry run" : "Sweep"}</td>
                  <td>{row.applications}</td>
                  <td>{row.files_deleted ?? 0}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function HiredToArchive({ rows, onArchived }) {
  const [asking, setAsking] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  async function archive() {
    setBusy(true);
    setError(null);
    try {
      await api.archiveApplication(asking);
      setAsking(null);
      onArchived();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card stack" aria-label="Hired candidates">
      <h2>Hired candidates</h2>
      <p className="muted">
        A hired candidate's application is kept until you archive it, for example once it is in the employment records.
        Archiving removes the personal data as the sweep would.
      </p>
      {error && <Alert variant="error">{error}</Alert>}
      {rows.length === 0 ? (
        <p>No hired candidate's application is waiting to be archived.</p>
      ) : (
        <ul className="stack">
          {rows.map((row) => (
            <li key={row.application_id}>
              <strong>{row.reference}</strong> · {row.job_title}{" "}
              {asking === row.application_id ? (
                <span role="group" aria-label={`Confirm archiving ${row.reference}`} className="btn-row">
                  <span>Remove this candidate's personal data? This cannot be undone.</span>
                  <Button small variant="danger" busy={busy} onClick={archive}>
                    Yes, archive
                  </Button>
                  <Button small variant="secondary" onClick={() => setAsking(null)} disabled={busy}>
                    Go back
                  </Button>
                </span>
              ) : (
                <Button small variant="secondary" onClick={() => setAsking(row.application_id)}>
                  Archive {row.reference}
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

// Admin page "Data retention": the policy, the next sweep, a dry-run preview, run now, the
// history of sweeps and the hired candidates waiting to be archived.
export default function DataRetention() {
  const overview = useLoad(() => api.retention(), []);
  const preview = useLoad(() => api.retentionPreview(), []);
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState(null);
  const [error, setError] = useState(null);

  async function runNow() {
    setBusy(true);
    setError(null);
    try {
      await api.runRetentionSweep();
      setConfirming(false);
      setNotice("The sweep is queued. It runs in the background; its result appears in the history.");
      overview.reload();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  function refresh() {
    overview.reload();
    preview.reload();
  }

  if (overview.loading && !overview.data) return <Loading />;
  if (overview.error && !overview.data)
    return (
      <div className="page">
        <h1>Data retention</h1>
        <Alert variant="error">{overview.error.message}</Alert>
      </div>
    );
  const { policy, next_sweep: next, history, hired_to_archive: hired } = overview.data;
  const due = preview.data?.totals?.applications ?? 0;

  return (
    <div className="page stack">
      <h1>Data retention</h1>
      <section className="card stack" aria-label="Policy">
        <h2>Policy</h2>
        <p>{policy.text}</p>
        <p className="muted">
          Retention period: {policy.retention_days_after_close} days after a job closes (the RETENTION_DAYS_AFTER_CLOSE
          setting). See docs/privacy.md for what is removed and what is kept.
        </p>
        <NextSweep next={next} />
        {notice && <Alert variant="success">{notice}</Alert>}
        {error && <Alert variant="error">{error}</Alert>}
        {!confirming ? (
          <div className="btn-row">
            <Button onClick={() => setConfirming(true)}>Run now</Button>
            <Button variant="secondary" onClick={refresh}>
              Refresh
            </Button>
          </div>
        ) : (
          <div className="stack" role="group" aria-label="Confirm sweep">
            <p>
              <strong>Run the sweep now?</strong>{" "}
              {due === 0
                ? "The preview shows nothing due, so nothing will be removed."
                : `It will remove the personal data of ${due} application${due === 1 ? "" : "s"} listed in the preview. This cannot be undone.`}
            </p>
            <div className="btn-row">
              <Button variant="danger" busy={busy} onClick={runNow}>
                Yes, run the sweep
              </Button>
              <Button variant="secondary" onClick={() => setConfirming(false)} disabled={busy}>
                Go back
              </Button>
            </div>
          </div>
        )}
      </section>
      {preview.error ? <Alert variant="error">{preview.error.message}</Alert> : <Preview preview={preview.data} />}
      <HiredToArchive rows={hired} onArchived={refresh} />
      <History history={history} />
    </div>
  );
}
