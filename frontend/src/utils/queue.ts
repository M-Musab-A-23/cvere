// Words for where background work stands, from the queue fields the API returns.

export type QueueFields = {
  job_status?: string | null;
  job_kind?: string | null;
  queue_position?: number | null;
};

export type QueueSnapshot = { model?: { busy: boolean; queued: number } | null } | null | undefined;

/** What the header says about the model worker, or null when the server could not be asked. */
export function queueSummary(queue: QueueSnapshot): string | null {
  if (!queue?.model) return null;
  const { busy, queued } = queue.model;
  if (busy) return queued === 0 ? "Model busy: no jobs waiting" : `Model busy: ${queued} ${queued === 1 ? "job" : "jobs"} queued`;
  return queued === 0 ? "Model idle" : `Model idle: ${queued} ${queued === 1 ? "job" : "jobs"} queued`;
}

/** "Queued, position 4" while a job waits, "Running" while it is taken; null otherwise. With a
 *  kind, a job of another kind is ignored. */
export function queueLabel(item: QueueFields | null | undefined, kind?: string): string | null {
  if (!item?.job_status || (kind && item.job_kind && item.job_kind !== kind)) return null;
  if (item.job_status === "running") return "Running";
  if (item.job_status === "queued") return item.queue_position ? `Queued, position ${item.queue_position}` : "Queued";
  return null;
}
