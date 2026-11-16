import { useCallback, useState } from "react";
import { api } from "../../../api.js";

/** Starts an assessment again. The server queues it; the page's own polling then shows it run. */
export function useReassess(applicationId: string, onStarted: () => void) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const start = useCallback(async () => {
    setError(null);
    setBusy(true);
    try {
      await api.assess(applicationId);
      onStarted();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }, [applicationId, onStarted]);
  return { busy, error, start };
}
