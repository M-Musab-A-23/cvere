import { forwardRef, useId, type HTMLAttributes, type ReactNode } from "react";
import { Icon } from "../../../components/ui/Icon";
import { cn } from "../../../utils/cn";
import { EmptyLane } from "./EmptyLane";
import type { LaneState } from "./laneState";
import type { Column } from "./types";

type Props = Omit<HTMLAttributes<HTMLElement>, "children"> & {
  column: Column;
  state?: LaneState;
  /** The lane the dragged card came from, for the words of the drag states. */
  sourceLabel?: string;
  /** How many cards the lane holds (after the filters). */
  count: number;
  /** True when a filter is hiding every card the lane has. */
  filtered?: boolean;
  children?: ReactNode;
};

// One entry per state. Every lane has the same 2px border, so a state only changes its colour and
// style and the lanes never change size. Colours come from the design tokens.
const STATE_CLASSES: Record<LaneState, string> = {
  idle: "border-line-subtle",
  source: "border-line-subtle",
  allowed: "border-dashed border-focus bg-tint-accent-bg",
  active: "-translate-y-1 border-solid border-focus bg-tint-accent-border shadow-card-hover motion-reduce:translate-y-0 motion-reduce:shadow-none",
  blocked: "border-line-subtle opacity-[0.45]",
};

/** One column of the board, shown as a lane: its title, its count and a scroll area for the cards.
 *  The lane scrolls inside itself, so a long column never makes the page scroll. Extra props and
 *  the ref go to the root, where the drop target attaches. */
export const Lane = forwardRef<HTMLElement, Props>(function Lane(
  { column, state = "idle", sourceLabel, count, filtered, children, className, ...rest },
  ref
) {
  const headingId = useId();
  const subtitle = state === "allowed" ? "Drop here to move" : state === "active" ? `Release to move to ${column.label}` : null;
  return (
    <section
      ref={ref}
      aria-labelledby={headingId}
      aria-disabled={state === "blocked" || undefined}
      data-state={state}
      data-testid={`column-${column.key}`}
      className={cn(
        "flex max-h-full min-h-[220px] min-w-[232px] flex-1 basis-[232px] flex-col gap-ds-xs rounded-card border-2 bg-overlay p-2",
        "transition-[opacity,border-color,background-color,transform,box-shadow] duration-fast ease-out motion-reduce:transition-none",
        STATE_CLASSES[state],
        className
      )}
      {...rest}
    >
      <header className="flex items-center justify-between gap-2 px-1">
        <div className="min-w-0">
          <h2 id={headingId} className="text-label-m text-ink">
            {column.label}
          </h2>
          {subtitle && <p className="truncate text-label-s text-ink-secondary">{subtitle}</p>}
          {state === "blocked" && (
            <p className="flex items-center gap-1 text-label-s text-ink-secondary">
              <Icon name="lock" size={16} className="shrink-0" />
              Not allowed from {sourceLabel ?? "here"}
            </p>
          )}
        </div>
        <span className="rounded-full bg-overlay px-2 py-px text-label-s text-ink-muted">
          <span className="sr-only">Candidates: </span>
          {count}
        </span>
      </header>
      {column.note && count > 0 && state !== "blocked" && <p className="px-1 text-label-s text-ink-muted">{column.note}</p>}
      {count === 0 ? (
        <EmptyLane filtered={filtered} note={column.note} />
      ) : (
        <ul className="m-0 flex min-h-0 flex-1 list-none flex-col gap-ds-xs overflow-y-auto p-1 [scrollbar-width:thin]">{children}</ul>
      )}
    </section>
  );
});
