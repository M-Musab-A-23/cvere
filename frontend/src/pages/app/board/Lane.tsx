import { forwardRef, useId, type HTMLAttributes, type ReactNode } from "react";
import { cn } from "../../../utils/cn";
import { EmptyLane } from "./EmptyLane";
import type { Column } from "./types";

/** How the lane looks while a card is dragged: it accepts the card (valid), the card is over it
 *  (over), or the server has no such move (refused). */
export type LaneState = "idle" | "valid" | "over" | "refused";

type Props = Omit<HTMLAttributes<HTMLElement>, "children"> & {
  column: Column;
  state?: LaneState;
  /** How many cards the lane holds (after the filters). */
  count: number;
  /** True when a filter is hiding every card the lane has. */
  filtered?: boolean;
  children?: ReactNode;
};

/** One column of the board, shown as a lane: its title, its count and a scroll area for the cards.
 *  The lane scrolls inside itself, so a long column never makes the page scroll. Extra props and
 *  the ref go to the root, where the drop target attaches. */
export const Lane = forwardRef<HTMLElement, Props>(function Lane(
  { column, state = "idle", count, filtered, children, className, ...rest },
  ref
) {
  const headingId = useId();
  return (
    <section
      ref={ref}
      aria-labelledby={headingId}
      aria-disabled={state === "refused" || undefined}
      data-state={state}
      data-testid={`column-${column.key}`}
      className={cn(
        "flex max-h-full min-h-[220px] min-w-[232px] flex-1 basis-[232px] flex-col gap-ds-xs rounded-card border border-line-subtle bg-overlay p-[10px]",
        "transition-[opacity,border-color,background-color] duration-fast ease-out motion-reduce:transition-none",
        state === "valid" && "border-dashed border-focus",
        state === "over" && "border-solid border-focus bg-glass",
        state === "refused" && "opacity-50",
        className
      )}
      {...rest}
    >
      <header className="flex items-center justify-between gap-2 px-1">
        <h2 id={headingId} className="text-label-m text-ink">
          {column.label}
        </h2>
        <span className="rounded-full bg-overlay px-2 py-px text-label-s text-ink-muted">
          <span className="sr-only">Candidates: </span>
          {count}
        </span>
      </header>
      {state === "refused" && <p className="px-1 text-label-s text-ink-secondary">Not allowed from here</p>}
      {column.note && count > 0 && state !== "refused" && <p className="px-1 text-label-s text-ink-muted">{column.note}</p>}
      {count === 0 ? (
        <EmptyLane filtered={filtered} note={column.note} />
      ) : (
        <ul className="m-0 flex min-h-0 flex-1 list-none flex-col gap-ds-xs overflow-y-auto p-1 [scrollbar-width:thin]">{children}</ul>
      )}
    </section>
  );
});
