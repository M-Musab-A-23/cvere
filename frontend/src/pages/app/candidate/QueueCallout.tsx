import { Callout } from "../../../components/ui/Callout";
import { queueLabel } from "../../../components/QueueIndicator.jsx";
import { formatElapsed } from "../../../utils/format.js";
import type { Application, Assessment } from "./types";

type Props = {
  application: Application | undefined | null;
  assessment: Assessment | undefined | null;
  parsePending: boolean;
  running: boolean;
  elapsed: number;
};

/** What the background queue is doing for this candidate: the CV being read, an assessment waiting
 *  or running (with the time it has taken), a failed assessment, or none started yet. */
export function QueueCallout({ application, assessment, parsePending, running, elapsed }: Props) {
  const status = assessment?.status;
  const parse = application ? queueLabel(application, "parse") : null;
  const assess = application ? queueLabel(application, "assess") : null;
  return (
    <>
      {parsePending && (
        <Callout tone="info" title="The CV is still being parsed" role="status">
          {parse && <span>{parse}.</span>}
        </Callout>
      )}
      {running && (
        <Callout tone="info" title={`Assessment ${status === "pending" ? "queued" : "running"}`} role="status">
          {status === "pending" && assess && <span>{assess} · </span>}
          <span data-testid="elapsed">{formatElapsed(elapsed)} elapsed</span>
        </Callout>
      )}
      {status === "failed" && (
        <Callout tone="danger" title="The last assessment failed" role="alert">
          {assessment?.error}
        </Callout>
      )}
      {status === "none" && !parsePending && (
        <Callout tone="info" title="Not assessed yet">
          This application has not been assessed yet.
        </Callout>
      )}
    </>
  );
}
