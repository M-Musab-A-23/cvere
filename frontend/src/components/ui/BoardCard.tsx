import { forwardRef, type HTMLAttributes } from "react";
import { cn } from "../../utils/cn";
import { Badge, type BadgeTone } from "./Badge";

type Props = HTMLAttributes<HTMLDivElement> & {
  /** The blinded reference, for example "CV-000142". */
  candidate: string;
  /** Shown when the ranking suggests this candidate. */
  suggested?: boolean;
  tier?: { label: string; tone: BadgeTone };
  fit?: number | null;
  /** Share of rubric dimensions with enough evidence, 0 to 100. */
  coverage?: number | null;
  notes?: number;
  /** True while the card is being dragged. */
  dragging?: boolean;
};

/** A candidate on the pipeline board. Spreads its props so a drag library can attach handlers. */
export const BoardCard = forwardRef<HTMLDivElement, Props>(function BoardCard(
  { candidate, suggested, tier, fit, coverage, notes = 0, dragging, className, ...rest },
  ref
) {
  return (
    <div
      ref={ref}
      data-interactive
      data-dragging={dragging || undefined}
      className={cn(
        "glass-card focus-ring flex cursor-grab touch-none flex-col gap-[10px] p-5 active:cursor-grabbing",
        dragging && "opacity-90 shadow-card-hover",
        className
      )}
      {...rest}
    >
      <div className="flex flex-wrap items-center justify-between gap-y-[6px]">
        <span className="font-mono text-mono-s text-ink">{candidate}</span>
        {suggested && <Badge tone="accent">Suggested</Badge>}
      </div>
      {tier && (
        <div>
          <Badge tone={tier.tone}>{tier.label}</Badge>
        </div>
      )}
      <dl className="flex gap-ds-md">
        <Stat label="Fit" value={fit == null ? "–" : String(fit)} />
        <Stat label="Coverage" value={coverage == null ? "–" : `${coverage}%`} />
        <Stat label="Notes" value={String(notes)} />
      </dl>
    </div>
  );
});

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex flex-col gap-[2px]">
      <dt className="text-label-s text-ink-muted">{label}</dt>
      <dd className="m-0 text-label-m text-ink">{value}</dd>
    </div>
  );
}
