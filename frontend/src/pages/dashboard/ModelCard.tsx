import { Icon } from "../../components/ui/Icon";
import type { DashboardQueue } from "../../types/api";
import { KIND_LABELS } from "./helpers";

/** The local model's queue: what is running now and the jobs by kind. */
export function ModelCard({ queue }: { queue: DashboardQueue }) {
  const running = queue.running ?? [];
  const kinds = Object.entries(queue.by_kind ?? {});
  return (
    <section aria-labelledby="queue-heading" className="glass-card flex flex-col gap-ds-sm p-5">
      <h2 id="queue-heading" className="flex items-center gap-2 text-h4 text-ink">
        <Icon name="cpu" size={18} />
        Local model
      </h2>
      <p className="text-label-s text-ink-muted">
        {queue.model.busy ? "Busy" : "Idle"}, {queue.model.queued} {queue.model.queued === 1 ? "job" : "jobs"} queued
      </p>
      {running.length === 0 ? (
        <p className="text-body-s text-ink-muted">Nothing is running.</p>
      ) : (
        <ul className="flex flex-col gap-1 text-body-s text-ink">
          {running.map((job) => (
            <li key={job.id}>
              Running: {KIND_LABELS[job.kind] ?? job.kind} ({Math.round(job.elapsed_seconds)} s)
            </li>
          ))}
        </ul>
      )}
      <table className="w-full text-left text-label-s">
        <caption className="sr-only">Jobs by kind</caption>
        <thead>
          <tr className="text-ink-muted">
            <th scope="col" className="py-1 font-medium">
              Kind
            </th>
            {["Queued", "Running", "Done", "Failed"].map((h) => (
              <th key={h} scope="col" className="py-1 text-right font-medium">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-line-subtle text-ink">
          {kinds.map(([kind, counts]) => (
            <tr key={kind}>
              <th scope="row" className="py-1 font-normal">
                {KIND_LABELS[kind] ?? kind}
              </th>
              <td className="py-1 text-right">{counts.queued}</td>
              <td className="py-1 text-right">{counts.running}</td>
              <td className="py-1 text-right">{counts.done}</td>
              <td className="py-1 text-right">{counts.failed}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
