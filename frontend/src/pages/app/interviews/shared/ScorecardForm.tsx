import { useEffect, useRef, useState } from "react";
import { api } from "../../../../api.js";
import { Button } from "../../../../components/ui/Button";
import { Callout } from "../../../../components/ui/Callout";
import { Textarea } from "../../../../components/ui/Textarea";
import { RECOMMENDATION_LABELS } from "./constants";
import { DimensionRating } from "./DimensionRating";
import { RadioOption } from "./RadioOption";
import { fromSaved, missing } from "./scorecard";
import type { Recommendation, SavedScorecard, ScorecardDimension, ScorecardDraft, SubmitOutcome } from "./types";

type Props = {
  bookingId: number | string;
  dimensions: readonly ScorecardDimension[];
  saved?: SavedScorecard | null;
  kitId?: number;
  onSubmitted?: (outcome: SubmitOutcome) => void;
  /** How long to wait after the last change before saving the draft, in milliseconds. */
  autosaveDelay?: number;
};

/** The scorecard: levels against the anchors, notes, a recommendation and a summary. Drafts save on
 *  their own; submitting locks it. A bias-check warning asks for a revision but does not block. */
export function ScorecardForm({ bookingId, dimensions, saved, kitId, onSubmitted, autosaveDelay = 800 }: Props) {
  const [card, setCard] = useState<ScorecardDraft>(() => fromSaved(saved, dimensions));
  const [status, setStatus] = useState(saved ? "Saved" : "");
  const [error, setError] = useState<string | null>(null);
  const [warning, setWarning] = useState<SubmitOutcome | null>(null);
  const [busy, setBusy] = useState(false);
  const locked = saved?.status === "submitted";
  const dirty = useRef(false);
  const latest = useRef(card);
  latest.current = card;

  useEffect(() => {
    if (!dirty.current || locked) return undefined;
    setStatus("Unsaved changes");
    const timer = setTimeout(async () => {
      try {
        await api.saveScorecard(bookingId, latest.current);
        dirty.current = false;
        setStatus("Saved");
      } catch (err) {
        setStatus("");
        setError((err as Error).message);
      }
    }, autosaveDelay);
    return () => clearTimeout(timer);
  }, [card, bookingId, autosaveDelay, locked]);

  function change(patch: Partial<ScorecardDraft>) {
    dirty.current = true;
    setWarning(null);
    setCard((c) => ({ ...c, ...patch }));
  }

  async function submit(confirm: boolean) {
    setBusy(true);
    setError(null);
    try {
      await api.saveScorecard(bookingId, latest.current);
      dirty.current = false;
      const out = (await api.submitScorecard(bookingId, { confirm, kitId } as { confirm?: boolean })) as SubmitOutcome;
      if (!out.submitted) {
        setWarning(out);
      } else {
        setWarning(null);
        onSubmitted?.(out);
      }
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const left = missing(card, dimensions);
  return (
    <form className="flex min-w-0 flex-col gap-ds-md" aria-label="Scorecard" onSubmit={(e) => e.preventDefault()}>
      <div className="flex flex-wrap items-center justify-between gap-ds-sm">
        <h2 className="text-h4 text-ink">Your scorecard</h2>
        <span className="text-label-s text-ink-muted" role="status" aria-live="polite" aria-label="Save status">
          {locked ? "Submitted and locked" : status}
        </span>
      </div>
      {locked && saved?.unlock_reason == null && (
        <Callout tone="info" title="Submitted">
          Only an admin can unlock it.
        </Callout>
      )}
      {saved?.unlock_reason && !locked && (
        <Callout tone="info" title="Unlocked for changes">
          Unlocked by {saved.unlocked_by}: {saved.unlock_reason}
        </Callout>
      )}
      {dimensions.map((dim) => (
        <DimensionRating
          key={dim.key}
          dimension={dim}
          disabled={locked}
          rating={card.ratings[dim.key]}
          onChange={(rating) => change({ ratings: { ...card.ratings, [dim.key]: rating } })}
        />
      ))}
      <fieldset disabled={locked} className="m-0 flex min-w-0 flex-col gap-ds-xs rounded-lg border border-line-subtle p-ds-md">
        <legend className="px-1 text-label-m text-ink">Overall recommendation</legend>
        <div className="flex flex-wrap gap-2">
          {(Object.entries(RECOMMENDATION_LABELS) as Array<[Recommendation, string]>).map(([value, label]) => (
            <RadioOption
              key={value}
              name="recommendation"
              checked={card.recommendation === value}
              onChange={() => change({ recommendation: value })}
              disabled={locked}
            >
              {label}
            </RadioOption>
          ))}
        </div>
      </fieldset>
      <Textarea label="Summary" rows={4} disabled={locked} value={card.summary} onChange={(e) => change({ summary: e.target.value })} />
      {warning && (
        <Callout tone="warning" title={warning.message ?? "Check the wording before you submit"} role="alert">
          <ul className="m-0 list-disc mt-1 pl-5">
            {warning.warnings.map((w) => (
              <li key={`${w.where}-${w.term}`}>
                {w.where}: &ldquo;{w.term}&rdquo; ({w.kind})
              </li>
            ))}
          </ul>
        </Callout>
      )}
      {error && (
        <Callout tone="danger" title="That did not work" role="alert">
          {error}
        </Callout>
      )}
      {!locked && (
        <div className="flex flex-wrap items-center gap-ds-sm">
          {warning ? (
            <Button variant="secondary" loading={busy} onClick={() => submit(true)}>
              Submit anyway
            </Button>
          ) : (
            <Button loading={busy} disabled={left.length > 0} onClick={() => submit(false)}>
              Submit scorecard
            </Button>
          )}
          {left.length > 0 && <span className="text-label-s text-ink-muted">Still needed: {left.join(", ")}</span>}
        </div>
      )}
    </form>
  );
}
