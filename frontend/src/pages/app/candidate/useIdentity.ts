import { useCallback, useEffect, useState } from "react";
import { api } from "../../../api.js";
import type { Identity } from "./types";

/** The candidate's name and contact, hidden until a person asks. Asking calls the server, which
 *  records who looked. Hiding it again, or moving to another candidate, goes back to blind. */
export function useIdentity(applicationId: string) {
  const [identity, setIdentity] = useState<Identity | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setIdentity(null);
    setError(null);
  }, [applicationId]);

  const reveal = useCallback(async () => {
    setError(null);
    setBusy(true);
    try {
      setIdentity((await api.revealIdentity(applicationId)) as Identity);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }, [applicationId]);

  const hide = useCallback(() => setIdentity(null), []);

  return { identity, busy, error, reveal, hide };
}
