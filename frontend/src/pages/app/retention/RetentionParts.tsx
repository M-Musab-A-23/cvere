import { Badge } from "../../../components/ui/Badge";
import { Button } from "../../../components/ui/Button";
import { Skeleton } from "../../../components/ui/Skeleton";
import { formatDate, formatDateTime } from "../../../utils/format.js";
import { Card } from "../candidate/Card";
import { previewSummary, type Overview, type Preview } from "./retentionTypes";
import { ScrollArea } from "../../../components/ui/ScrollArea";

const TH = "px-ds-sm py-[10px] text-left text-label-s font-medium text-ink-muted";
const TD = "px-ds-sm py-ds-sm align-middle text-body-s text-ink-secondary";
const NUM = "text-right tabular-nums";

export function NextSweep({ next }: { next: Overview["next_sweep"] }) {
  if (next.pending === "running") return <p className="m-0 text-body-s text-ink">A sweep is running now.</p>;
  if (next.pending === "queued") return <p className="m-0 text-body-s text-ink">A sweep is queued and will start shortly.</p>;
  return (
    <p className="m-0 text-body-s text-ink">
      Next sweep: <strong>{formatDateTime(next.at)}</strong>
      {next.last_run_at ? <> (last run {formatDateTime(next.last_run_at)})</> : <> (it has not run yet)</>}
    </p>
  );
}

/** What a sweep now would remove. Reading it changes nothing. */
export function PreviewCard({ preview }: { preview: Preview | null }) {
  return (
    <Card title="Dry-run preview" subtitle={preview ? `What a sweep now would remove, for jobs closed before ${formatDate(preview.cutoff)}. Nothing is changed by this preview.` : undefined}>
      {!preview ? (
        <Skeleton className="h-32 w-full" />
      ) : preview.applications.length === 0 ? (
        <p className="m-0 text-body-s text-ink">Nothing is due for removal.</p>
      ) : (
        <>
          <p className="m-0 text-body-s text-ink">{previewSummary(preview.totals)}</p>
          <ScrollArea label="Applications due for removal, scrolls sideways" className="rounded-lg border border-line-subtle">
            <table className="w-full min-w-[820px] border-collapse text-left">
              <caption className="sr-only">Applications a sweep now would remove</caption>
              <thead>
                <tr className="border-b border-line-subtle bg-overlay">
                  <th scope="col" className={TH}>Reference</th>
                  <th scope="col" className={TH}>Job</th>
                  <th scope="col" className={TH}>Job closed</th>
                  <th scope="col" className={TH}>Stage</th>
                  <th scope="col" className={TH}>Personal fields</th>
                  <th scope="col" className={TH}>CV file</th>
                  <th scope="col" className={`${TH} ${NUM}`}>Offer letters</th>
                  <th scope="col" className={TH}>Self-ID answers</th>
                </tr>
              </thead>
              <tbody>
                {preview.applications.map((item) => (
                  <tr key={item.application_id} className="border-b border-line-subtle last:border-b-0">
                    <th scope="row" className={`${TD} font-mono text-mono-s text-ink`}>
                      {item.reference}
                    </th>
                    <td className={TD}>{item.job_title}</td>
                    <td className={TD}>{formatDate(item.job_closed_at)}</td>
                    <td className={TD}>{item.stage}</td>
                    <td className={TD}>{item.personal_fields.join(", ") || "–"}</td>
                    <td className={TD}>{item.cv_file ? "Yes" : "No"}</td>
                    <td className={`${TD} ${NUM}`}>{item.offer_letters}</td>
                    <td className={TD}>{item.demographics ? "Yes" : "No"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </ScrollArea>
        </>
      )}
    </Card>
  );
}

export function HistoryCard({ history }: { history: Overview["history"] }) {
  return (
    <Card title="Sweep history">
      {history.length === 0 ? (
        <p className="m-0 text-body-s text-ink">No sweep has run yet.</p>
      ) : (
        <ScrollArea label="Sweep history, scrolls sideways" className="rounded-lg border border-line-subtle">
          <table className="w-full min-w-[560px] border-collapse text-left">
            <caption className="sr-only">Sweep history</caption>
            <thead>
              <tr className="border-b border-line-subtle bg-overlay">
                <th scope="col" className={TH}>When</th>
                <th scope="col" className={TH}>By</th>
                <th scope="col" className={TH}>Kind</th>
                <th scope="col" className={`${TH} ${NUM}`}>Applications</th>
                <th scope="col" className={`${TH} ${NUM}`}>Files deleted</th>
              </tr>
            </thead>
            <tbody>
              {history.map((row) => (
                <tr key={row.id} className="border-b border-line-subtle last:border-b-0">
                  <td className={TD}>{formatDateTime(row.at)}</td>
                  <td className={TD}>{row.actor_email ? `${row.actor} (${row.actor_email})` : row.actor}</td>
                  <td className={TD}>
                    <Badge tone="neutral" noDot>
                      {row.dry_run ? "Dry run" : "Sweep"}
                    </Badge>
                  </td>
                  <td className={`${TD} ${NUM}`}>{row.applications}</td>
                  <td className={`${TD} ${NUM}`}>{row.files_deleted ?? 0}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </ScrollArea>
      )}
    </Card>
  );
}

type HiredProps = { rows: Overview["hired_to_archive"]; onArchive: (row: Overview["hired_to_archive"][number]) => void };

/** Hired candidates' applications are kept until a person archives them. */
export function HiredCard({ rows, onArchive }: HiredProps) {
  return (
    <Card
      title="Hired candidates"
      subtitle="A hired candidate's application is kept until you archive it, for example once it is in the employment records. Archiving removes the personal data as the sweep would."
    >
      {rows.length === 0 ? (
        <p className="m-0 text-body-s text-ink">No hired candidate&apos;s application is waiting to be archived.</p>
      ) : (
        <ul className="m-0 flex list-none flex-col gap-ds-xs p-0">
          {rows.map((row) => (
            <li key={row.application_id} className="flex flex-wrap items-center justify-between gap-ds-sm border-b border-line-subtle pb-ds-xs text-body-s text-ink last:border-b-0">
              <span>
                <strong className="font-mono">{row.reference}</strong> · {row.job_title}
              </span>
              <Button variant="ghost" onClick={() => onArchive(row)}>
                Archive {row.reference}
              </Button>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
