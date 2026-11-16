import { useState } from "react";
import { api } from "../../../api.js";
import { PageError } from "../../../components/app/PageError";
import { PageHeader } from "../../../components/app/PageHeader";
import { Button } from "../../../components/ui/Button";
import { Callout } from "../../../components/ui/Callout";
import { Modal } from "../../../components/ui/Modal";
import { Skeleton } from "../../../components/ui/Skeleton";
import { useToast } from "../../../components/ui/Toast";
import useLoad from "../../../utils/useLoad.js";
import { Card } from "../candidate/Card";
import { HiredCard, HistoryCard, NextSweep, PreviewCard } from "./RetentionParts";
import { sweepWarning, type Overview, type Preview } from "./retentionTypes";

type Asking = { kind: "sweep" } | { kind: "archive"; row: Overview["hired_to_archive"][number] };

/** /app/retention (admins): the retention policy, the next sweep, a dry-run preview, run now, the
 *  history and the hired candidates waiting to be archived. Removing data always asks first. */
export default function DataRetention() {
  const overview = useLoad<Overview>(() => api.retention() as Promise<Overview>, []);
  const preview = useLoad<Preview>(() => api.retentionPreview() as Promise<Preview>, []);
  const [asking, setAsking] = useState<Asking | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const toast = useToast();

  function refresh() {
    overview.reload();
    preview.reload();
  }

  async function confirm() {
    if (!asking) return;
    setBusy(true);
    setError(null);
    try {
      if (asking.kind === "sweep") {
        await api.runRetentionSweep();
        toast.show({ message: "The sweep is queued. Its result appears in the history." });
      } else {
        await api.archiveApplication(asking.row.application_id);
        toast.show({ message: `${asking.row.reference} was archived` });
      }
      setAsking(null);
      refresh();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const header = (
    <PageHeader
      overline="Admin"
      title="Data retention"
      description="When candidates' personal data is removed, what a sweep would remove now, and what has been removed."
      actions={
        overview.data ? (
          <Button variant="secondary" icon="refresh" onClick={refresh}>
            Refresh
          </Button>
        ) : undefined
      }
    />
  );

  if (overview.loading && !overview.data) {
    return (
      <div className="flex min-w-0 flex-col gap-ds-md">
        {header}
        <div role="status" aria-label="Loading data retention" className="flex flex-col gap-ds-md">
          <Skeleton className="h-40 w-full" />
          <Skeleton className="h-40 w-full" />
        </div>
      </div>
    );
  }
  if (!overview.data) {
    return (
      <div className="flex min-w-0 flex-col gap-ds-md">
        {header}
        <PageError title="Data retention could not be loaded" message={overview.error?.message} onRetry={overview.retry} />
      </div>
    );
  }

  const { policy, next_sweep: next, history, hired_to_archive: hired } = overview.data;
  const due = preview.data?.totals?.applications ?? 0;
  return (
    <div className="flex min-w-0 flex-col gap-ds-md">
      {header}
      <Card title="Policy">
        <p className="m-0 text-body-s text-ink">{policy.text}</p>
        <p className="m-0 text-label-s text-ink-muted">
          Retention period: {policy.retention_days_after_close} days after a job closes (the RETENTION_DAYS_AFTER_CLOSE setting). See
          docs/privacy.md for what is removed and what is kept.
        </p>
        <NextSweep next={next} />
        <div>
          <Button variant="danger" onClick={() => setAsking({ kind: "sweep" })}>
            Run now
          </Button>
        </div>
      </Card>
      {preview.error && !preview.data ? (
        <PageError title="The preview could not be loaded" message={preview.error.message} onRetry={preview.retry} />
      ) : (
        <PreviewCard preview={preview.data} />
      )}
      <HiredCard rows={hired} onArchive={(row) => setAsking({ kind: "archive", row })} />
      <HistoryCard history={history} />
      <Modal
        open={asking !== null}
        title={asking?.kind === "archive" ? `Archive ${asking.row.reference}` : "Run the sweep now"}
        onClose={() => !busy && setAsking(null)}
      >
        <p className="m-0 text-body-s text-ink-secondary">
          {asking?.kind === "archive" ? "Remove this candidate's personal data? This cannot be undone." : sweepWarning(due)}
        </p>
        {error && (
          <Callout tone="danger" title="Nothing was removed" role="alert">
            {error}
          </Callout>
        )}
        <div className="flex flex-wrap justify-end gap-ds-xs">
          <Button variant="ghost" onClick={() => setAsking(null)} disabled={busy}>
            Go back
          </Button>
          <Button variant="danger" loading={busy} onClick={confirm}>
            {asking?.kind === "archive" ? "Yes, archive" : "Yes, run the sweep"}
          </Button>
        </div>
      </Modal>
    </div>
  );
}
