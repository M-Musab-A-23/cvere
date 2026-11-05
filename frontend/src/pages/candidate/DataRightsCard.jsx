import { useState } from "react";
import Alert from "../../components/Alert.jsx";
import Button from "../../components/Button.jsx";
import { Checkbox } from "../../components/Field.jsx";
import { api } from "../../api.js";

// What the export leaves out, said before the candidate downloads it (the file explains it too).
const NOT_INCLUDED =
  "It does not include the hiring team's internal notes, other candidates, or the names and scores of interviewers.";

const EFFECT = {
  withdraw:
    "This withdraws your application: it will no longer be considered and any interview you booked is cancelled. Your personal details, CV and optional answers are then removed.",
  anonymise:
    "Your personal details, CV and optional answers are removed. The decision on your application is kept without your details, so that we can account for it and check our process is fair.",
};

// Saves the export as a file in the browser. Falls back to doing nothing where downloads are not
// possible (tests); the notice still says the copy was prepared.
function saveAsFile(data, reference) {
  if (typeof URL.createObjectURL !== "function") return;
  const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `${reference || "my-application"}.json`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

// "Your data": the retention period in plain language, "Download my data" and "Delete my
// application", each confirmed first.
export default function DataRightsCard({ token, retention, onDeleted }) {
  const [asking, setAsking] = useState(null); // "export" | "delete"
  const [understood, setUnderstood] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);

  if (!retention) return null;

  function ask(what) {
    setAsking(what);
    setUnderstood(false);
    setError(null);
    setNotice(null);
  }

  async function run() {
    setBusy(true);
    setError(null);
    try {
      if (asking === "export") {
        const data = await api.exportMyData(token);
        saveAsFile(data, data?.reference);
        setNotice("A copy of your data has been downloaded as a JSON file.");
        setAsking(null);
      } else {
        const result = await api.deleteMyApplication(token);
        onDeleted(result);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card stack" aria-label="Your data">
      <h2>Your data</h2>
      <p>{retention.text}</p>
      {notice && <Alert variant="success">{notice}</Alert>}
      {error && <Alert variant="error">{error}</Alert>}
      {!asking && (
        <div className="btn-row">
          <Button variant="secondary" onClick={() => ask("export")}>
            Download my data
          </Button>
          {retention.can_delete && (
            <Button variant="danger" onClick={() => ask("delete")}>
              Delete my application
            </Button>
          )}
        </div>
      )}
      {!retention.can_delete && (
        <p className="muted">To have your application removed, please contact the hiring team.</p>
      )}
      {asking === "export" && (
        <div className="stack" role="group" aria-label="Confirm download">
          <p>
            <strong>Download a copy of your data?</strong> You will get a JSON file with what you sent us, what we
            read from your CV, the checks of what it says, what we have shown you about decisions and feedback, and
            your optional answers. {NOT_INCLUDED} The file explains why.
          </p>
          <div className="btn-row">
            <Button busy={busy} onClick={run}>
              Yes, download
            </Button>
            <Button variant="secondary" onClick={() => setAsking(null)} disabled={busy}>
              Go back
            </Button>
          </div>
        </div>
      )}
      {asking === "delete" && (
        <div className="stack" role="group" aria-label="Confirm deletion">
          <p>
            <strong>Delete your application?</strong> {EFFECT[retention.delete_effect]} This cannot be undone, and this
            status link will stop working. You may want to download your data first.
          </p>
          <Checkbox
            label="I understand that this cannot be undone"
            checked={understood}
            onChange={(e) => setUnderstood(e.target.checked)}
          />
          <div className="btn-row">
            <Button variant="danger" busy={busy} disabled={!understood} onClick={run}>
              Yes, delete my application
            </Button>
            <Button variant="secondary" onClick={() => setAsking(null)} disabled={busy}>
              Go back
            </Button>
          </div>
        </div>
      )}
    </section>
  );
}
