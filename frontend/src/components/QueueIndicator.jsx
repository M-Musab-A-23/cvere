import { useEffect, useState } from "react";
import { api } from "../api.js";

const POLL_MS = 5000;

// What the header says about the model worker, or null when the server could not be asked.
export function queueSummary(queue) {
  if (!queue?.model) return null;
  const { busy, queued } = queue.model;
  if (busy) {
    return queued === 0
      ? "Model busy: no jobs waiting"
      : `Model busy: ${queued} ${queued === 1 ? "job" : "jobs"} queued`;
  }
  return queued === 0 ? "Model idle" : `Model idle: ${queued} ${queued === 1 ? "job" : "jobs"} queued`;
}

// "Queued, position 4" while a job waits, "Running" while it is taken; null otherwise.
export function queueLabel(item, kind) {
  if (!item?.job_status || (kind && item.job_kind && item.job_kind !== kind)) return null;
  if (item.job_status === "running") return "Running";
  if (item.job_status === "queued") {
    return item.queue_position ? `Queued, position ${item.queue_position}` : "Queued";
  }
  return null;
}

// A small status in the recruiter header. Refreshes itself while the page is open.
export default function QueueIndicator() {
  const [queue, setQueue] = useState(null);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        const data = await api.queue();
        if (!cancelled) setQueue(data);
      } catch {
        if (!cancelled) setQueue(null);
      }
    }
    load();
    const timer = setInterval(load, POLL_MS);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, []);

  const text = queueSummary(queue);
  if (!text) return null;
  const busy = queue.model.busy;
  return (
    <span className={`queue-indicator ${busy ? "queue-indicator--busy" : ""}`.trim()} role="status">
      {text}
    </span>
  );
}
