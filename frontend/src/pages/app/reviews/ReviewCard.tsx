import { useState } from "react";
import { Link } from "react-router-dom";
import { Badge } from "../../../components/ui/Badge";
import { Button } from "../../../components/ui/Button";
import { Callout } from "../../../components/ui/Callout";
import { Textarea } from "../../../components/ui/Textarea";
import { formatDateTime } from "../../../utils/format.js";
import { RadioOption } from "../interviews/shared/RadioOption";

export const MIN_RESPONSE = 20;

export type ReviewRequest = {
  id: number;
  application_id: number;
  label: string;
  job_title: string;
  created_at: string | null;
  message: string | null;
  status: "open" | "resolved";
  outcome?: "upheld" | "changed" | null;
  response?: string | null;
  resolved_by?: string | null;
};

type Props = {
  item: ReviewRequest;
  onResolve: (outcome: "upheld" | "changed", response: string) => Promise<void>;
};

const OUTCOME_LABELS = { upheld: "Upheld", changed: "Changed" } as const;

/** One candidate's request for a human review. Resolving it needs a response the candidate reads. */
export function ReviewCard({ item, onResolve }: Props) {
  const [outcome, setOutcome] = useState<"upheld" | "changed">("upheld");
  const [response, setResponse] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const short = response.trim().length < MIN_RESPONSE;

  async function resolve() {
    setBusy(true);
    setError(null);
    try {
      await onResolve(outcome, response.trim());
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <article aria-label={`Review request for ${item.label}`} className="glass-card flex min-w-0 flex-col gap-ds-sm p-ds-lg">
      <div className="flex flex-wrap items-start justify-between gap-ds-sm">
        <div className="flex min-w-0 flex-col gap-1">
          <h2 className="text-h4 text-ink">
            <Link to={`/app/candidates/${item.application_id}?tab=decision`} className="focus-ring rounded-sm font-mono underline-offset-2 hover:underline">
              {item.label}
            </Link>
          </h2>
          <p className="m-0 text-body-s text-ink-muted">
            {item.job_title} · asked {formatDateTime(item.created_at)}
          </p>
        </div>
        <Badge tone={item.status === "open" ? "info" : "neutral"}>{item.status === "open" ? "Open" : "Resolved"}</Badge>
      </div>
      <blockquote className="m-0 border-l-2 border-line-strong pl-ds-sm text-body-s text-ink">
        {item.message ?? <span className="text-ink-muted">The candidate left no message.</span>}
      </blockquote>
      {item.status === "open" ? (
        <>
          <fieldset className="m-0 flex min-w-0 flex-col gap-ds-xs border-0 p-0">
            <legend className="mb-1 p-0 text-label-m text-ink">Outcome</legend>
            <div className="flex flex-wrap gap-2">
              <RadioOption name={`outcome-${item.id}`} checked={outcome === "upheld"} onChange={() => setOutcome("upheld")}>
                Upheld: the decision stands
              </RadioOption>
              <RadioOption name={`outcome-${item.id}`} checked={outcome === "changed"} onChange={() => setOutcome("changed")}>
                Changed: decide again
              </RadioOption>
            </div>
          </fieldset>
          <Textarea
            label="Response to the candidate"
            rows={3}
            value={response}
            onChange={(e) => setResponse(e.target.value)}
            helper={`The candidate reads this. At least ${MIN_RESPONSE} characters${short ? `; ${MIN_RESPONSE - response.trim().length} to go` : ""}.`}
          />
          {outcome === "changed" && (
            <p className="m-0 text-body-s text-ink-muted">The application goes back so that you can record a new decision in the usual way.</p>
          )}
          {error && (
            <Callout tone="danger" title="The request was not resolved" role="alert">
              {error}
            </Callout>
          )}
          <div>
            <Button loading={busy} disabled={short} onClick={resolve}>
              Resolve the request
            </Button>
          </div>
        </>
      ) : (
        <p className="m-0 flex flex-wrap items-center gap-2 text-body-s text-ink">
          <Badge tone="neutral">{item.outcome ? OUTCOME_LABELS[item.outcome] : "Resolved"}</Badge>
          <span>
            by {item.resolved_by}: {item.response}
          </span>
        </p>
      )}
    </article>
  );
}
