import { forwardRef, type HTMLAttributes, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { CvSecurityMarker } from "../../../components/app/CvSecurityMarker";
import { cn } from "../../../utils/cn";
import { CardBadges } from "./CardBadges";
import type { Card } from "./types";

type Props = Omit<HTMLAttributes<HTMLDivElement>, "children"> & {
  card: Card;
  /** The stage detail of the lane, for example "Scheduled" in Interview. */
  subLabel?: string;
  /** True while the card is being dragged: its place in the lane becomes a dashed slot of the same
   *  height, labelled with the lane it came from. */
  dragging?: boolean;
  /** True for a moment after the card was moved, so the eye can find it in its new lane. */
  flash?: boolean;
  /** The name of the lane the card is dragged from, for the slot's label. */
  sourceLabel?: string;
  /** True for the copy that follows the pointer. */
  overlay?: boolean;
  /** The "Move to..." menu. */
  actions?: ReactNode;
  /** A line under the code, used by the copy that follows the pointer. */
  chip?: ReactNode;
};

/** A candidate on the board (Figma "Board card"). It shows the blinded code, never the name. The
 *  code is a link to the candidate page. Extra props go to the root so a drag library can attach
 *  its handlers and ref. */
export const BoardCardView = forwardRef<HTMLDivElement, Props>(function BoardCardView(
  { card, subLabel, dragging, flash, sourceLabel, overlay, actions, chip, className, ...rest },
  ref
) {
  const fit = card.fit_adjusted == null ? "-" : String(Math.round(card.fit_adjusted));
  const coverage = card.coverage == null ? "-" : `${Math.round(card.coverage * 100)}%`;
  const body = (
    <>
      <div className="flex items-start justify-between gap-x-2 gap-y-1">
        <Link
          to={`/app/candidates/${card.application_id}`}
          draggable={false}
          tabIndex={overlay ? -1 : undefined}
          className="focus-ring min-w-0 rounded-sm font-mono text-mono-s text-ink no-underline hover:underline"
        >
          {card.label}
        </Link>
        <span className="ml-auto flex shrink-0 items-center gap-x-2">
          <CvSecurityMarker flags={card.parse_flags} />
          {actions}
        </span>
      </div>
      {chip}
      <CardBadges card={card} subLabel={subLabel} subTone={card.stage === "interviewed" ? "success" : "info"} />
      <dl className="m-0 flex flex-wrap gap-x-ds-md gap-y-1">
        <Stat label="Fit" value={fit} />
        <Stat label="Coverage" value={coverage} />
        <Stat label="Notes" value={String(card.note_count)} aria-label={`${card.note_count} notes`} />
      </dl>
    </>
  );
  return (
    <div
      ref={ref}
      role="group"
      aria-label={card.label}
      data-card-id={card.application_id}
      aria-hidden={overlay || undefined}
      data-interactive
      data-dragging={dragging || undefined}
      data-flash={flash || undefined}
      className={cn(
        "glass-card focus-ring relative flex min-w-0 flex-col p-4",
        dragging && "border-dashed border-focus bg-transparent shadow-none backdrop-blur-none hover:translate-y-0",
        flash && "outline outline-2 outline-offset-2 outline-focus",
        overlay &&
          "cursor-grabbing shadow-card-hover [transform:rotate(2deg)] hover:[transform:rotate(2deg)] motion-reduce:shadow-none motion-reduce:[transform:none] motion-reduce:hover:[transform:none]",
        className
      )}
      {...rest}
    >
      <div aria-hidden={dragging || undefined} className={cn("flex flex-col gap-[10px]", dragging && "invisible")}>
        {body}
      </div>
      {dragging && (
        <span data-testid="drag-slot" className="absolute inset-0 flex items-center justify-center text-label-s text-ink-secondary">
          From {sourceLabel ?? "this lane"}
        </span>
      )}
    </div>
  );
});

function Stat({ label, value, ...rest }: { label: string; value: string; "aria-label"?: string }) {
  return (
    <div className="flex flex-col gap-[2px]">
      <dt className="text-label-s text-ink-muted">{label}</dt>
      <dd className="m-0 text-label-m text-ink" {...rest}>
        {value}
      </dd>
    </div>
  );
}
