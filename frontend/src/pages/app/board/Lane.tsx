import { forwardRef, useId, type HTMLAttributes, type ReactNode } from "react";
import { cn } from "../../../utils/cn";
import { EmptyLane } from "./EmptyLane";
import type { Column } from "./types";

type Props = Omit<HTMLAttributes<HTMLElement>, "children"> & {
  column: Column;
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
  { column, count, filtered, children, className, ...rest },
  ref
) {
  const headingId = useId();
  return (
    <section
      ref={ref}
      aria-labelledby={headingId}
      data-testid={`column-${column.key}`}
      className={cn(
        "flex max-h-full min-h-[220px] w-[272px] shrink-0 flex-col gap-ds-xs rounded-card border border-line-subtle bg-overlay p-[10px]",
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
      {column.note && count > 0 && <p className="px-1 text-label-s text-ink-muted">{column.note}</p>}
      {count === 0 ? (
        <EmptyLane filtered={filtered} note={column.note} />
      ) : (
        <ul className="m-0 flex min-h-0 flex-1 list-none flex-col gap-ds-xs overflow-y-auto p-1 [scrollbar-width:thin]">{children}</ul>
      )}
    </section>
  );
});
