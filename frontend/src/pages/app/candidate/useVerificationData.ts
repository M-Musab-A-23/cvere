import { api } from "../../../api.js";
import useLoad from "../../../utils/useLoad.js";
import type { VerificationData } from "./types";

/** The verification of one application: its counts and the checked claims. Not asked for until the
 *  CV has been read, because there is nothing to verify before that. */
export function useVerificationData(applicationId: string, enabled: boolean) {
  return useLoad<VerificationData | null>(
    () => (enabled ? (api.verification(applicationId) as Promise<VerificationData>) : Promise.resolve(null)),
    [applicationId, enabled]
  );
}
