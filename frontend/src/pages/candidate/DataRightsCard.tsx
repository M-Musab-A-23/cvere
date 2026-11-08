import { useState } from "react";
import { Button, Callout, Checkbox, SectionCard } from "../../components/ui";
import { api } from "../../api.js";
import type { StatusRetention } from "../../types/api";

// What the export leaves out, said before the candidate downloads it (the file explains it too).
const NOT_INCLUDED =
  "It does not include the hiring team's internal notes, other candidates, or the names and scores of interviewers.";

const EFFECT: Record<string, string> = {
  withdraw:
    "This withdraws your application: it will no longer be considered and any interview you booked is cancelled. Your personal details, CV and optional answers are then removed.",
  anonymise:
    "Your personal details, CV and optional answers are removed. The decision on your application is kept without your details, so that we can account for it and check our process is fair.",
};

// Saves the export as a file in the browser. Falls back to doing nothing where downloads are not
// possible (tests); the notice still says the copy was prepared.
function saveAsFile(data: unknown, reference?: string) {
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

type Props = { token: string; retention: StatusRetention | null; onDeleted: (result: { message: string }) => void };

// "Your data": the retention period in plain language, "Download my data" and "Delete my
// application", each confirmed first.
export default function DataRightsCard({ token, retention, onDeleted }: Props) {
  const [asking, setAsking] = useState<"export" | "delete" | null>(null);
  const [understood, setUnderstood] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  if (!retention) return null;

  function ask(what: "export" | "delete") {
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
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <SectionCard title="Your data" icon="lock">
      <p className="text-body-s text-ink-muted">{retention.text}</p>
      {notice && <Callout tone="success" role="status" title={notice} />}
      {error && (
        <Callout tone="danger" title="That did not work" role="alert">
          {error}
        </Callout>
      )}
      {!asking && (
        <div className="flex flex-wrap items-center gap-3">
          <Button variant="secondary" onClick={() => ask("export")}>
            Download my data
          </Button>
          {retention.can_delete && (
            <Button variant="ghost" onClick={() => ask("delete")}>
              Delete my application
            </Button>
          )}
        </div>
      )}
      {!retention.can_delete && (
        <p className="text-label-s text-ink-muted">To have your application removed, please contact the hiring team.</p>
      )}
      {asking === "export" && (
        <div role="group" aria-label="Confirm download" className="flex flex-col gap-3 rounded-lg border border-line-subtle p-4">
          <p className="text-body-s text-ink-secondary">
            <strong className="text-ink">Download a copy of your data?</strong> You will get a JSON file with what you
            sent us, what we read from your CV, the checks of what it says, what we have shown you about decisions and
            feedback, and your optional answers. {NOT_INCLUDED} The file explains why.
          </p>
          <div className="flex flex-wrap gap-3">
            <Button loading={busy} onClick={run}>
              Yes, download
            </Button>
            <Button variant="secondary" onClick={() => setAsking(null)} disabled={busy}>
              Go back
            </Button>
          </div>
        </div>
      )}
      {asking === "delete" && (
        <div role="group" aria-label="Confirm deletion" className="flex flex-col gap-3 rounded-lg border border-line-subtle p-4">
          <p className="text-body-s text-ink-secondary">
            <strong className="text-ink">Delete your application?</strong> {EFFECT[retention.delete_effect]} This cannot
            be undone, and this status link will stop working. You may want to download your data first.
          </p>
          <Checkbox
            label="I understand that this cannot be undone"
            checked={understood}
            onChange={(e) => setUnderstood(e.target.checked)}
          />
          <div className="flex flex-wrap gap-3">
            <Button variant="danger" loading={busy} disabled={!understood} onClick={run}>
              Yes, delete my application
            </Button>
            <Button variant="secondary" onClick={() => setAsking(null)} disabled={busy}>
              Go back
            </Button>
          </div>
        </div>
      )}
    </SectionCard>
  );
}
