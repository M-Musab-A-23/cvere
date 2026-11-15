import { forwardRef, type HTMLAttributes, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { cn } from "../../../utils/cn";
import { CardBadges } from "./CardBadges";
import type { Card } from "./types";

type Props = Omit<HTMLAttributes<HTMLDivElement>, "children"> & {
  card: Card;
  /** The stage detail of the lane, for example "Scheduled" in Interview. */
  subLabel?: string;
  /** True while the card is being dragged: it stays in the lane as a faded placeholder. */
  dragging?: boolean;
  /** True for the copy that follows the pointer. */
  overlay?: boolean;
  /** The "Move to..." menu. */
  actions?: ReactNode;
};

/** A candidate on the board (Figma "Board card"). It shows the blinded code, never the name. The
 *  code is a link to the candidate page. Extra props go to the root so a drag library can attach
 *  its handlers and ref. */
export const BoardCardView = forwardRef<HTMLDivElement, Props>(function BoardCardView(
  { card, subLabel, dragging, overlay, actions, className, ...rest },
  ref
) {
  const fit = card.fit_adjusted == null ? "-" : String(Math.round(card.fit_adjusted));
  const coverage = card.coverage == null ? "-" : `${Math.round(card.coverage * 100)}%`;
  return (
    <div
      ref={ref}
      role="group"
      aria-label={card.label}
      data-card-id={card.application_id}
      aria-hidden={overlay || undefined}
      data-interactive
      data-dragging={dragging || undefined}
      className={cn(
        "glass-card focus-ring flex min-w-0 flex-col gap-[10px] p-4",
        dragging && "opacity-40",
        overlay && "cursor-grabbing shadow-card-hover",
        className
      )}
      {...rest}
    >
      <div className="flex items-start justify-between gap-x-2 gap-y-1">
        <Link
          to={`/app/applications/${card.application_id}`}
          draggable={false}
          tabIndex={overlay ? -1 : undefined}
          className="focus-ring min-w-0 rounded-sm font-mono text-mono-s text-ink no-underline hover:underline"
        >
          {card.label}
        </Link>
        {actions}
      </div>
      <CardBadges card={card} subLabel={subLabel} subTone={card.stage === "interviewed" ? "success" : "info"} />
      <dl className="m-0 flex flex-wrap gap-x-ds-md gap-y-1">
        <Stat label="Fit" value={fit} />
        <Stat label="Coverage" value={coverage} />
        <Stat label="Notes" value={String(card.note_count)} aria-label={`${card.note_count} notes`} />
      </dl>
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
