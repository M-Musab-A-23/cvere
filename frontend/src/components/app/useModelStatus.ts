import { useEffect, useState } from "react";
import { api } from "../../api.js";
import { queueSummary } from "../QueueIndicator.jsx";

const POLL_MS = 5000;

export type ModelStatus = { label: string; busy: boolean };

/** What the top bar says about the local model, from GET /api/jobs/queue, refreshed while the page
 *  is open. Null until the server has answered, and again when it cannot be asked: the pill is
 *  then left out instead of showing a guess. */
export function useModelStatus(): ModelStatus | null {
  const [status, setStatus] = useState<ModelStatus | null>(null);
  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        const queue = await api.queue();
        const label = queueSummary(queue);
        if (!cancelled) setStatus(label ? { label, busy: Boolean(queue.model.busy) } : null);
      } catch {
        if (!cancelled) setStatus(null);
      }
    }
    load();
    const timer = setInterval(load, POLL_MS);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, []);
  return status;
}
