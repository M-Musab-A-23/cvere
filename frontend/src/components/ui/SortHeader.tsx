import type { ReactNode } from "react";
import { cn } from "../../utils/cn";
import { Icon } from "./Icon";

type Props = {
  label: ReactNode;
  /** The column's sort state, or none when another column is sorted. */
  direction: "ascending" | "descending" | "none";
  onSort: () => void;
  align?: "left" | "right";
  className?: string;
};

/** A table header cell that sorts its column. It carries aria-sort, and the button says which way
 *  the next click sorts. */
export function SortHeader({ label, direction, onSort, align = "left", className }: Props) {
  return (
    <th
      scope="col"
      aria-sort={direction}
      className={cn("px-5 py-[10px] text-label-s font-medium text-ink-muted", align === "right" ? "text-right" : "text-left", className)}
    >
      <button
        type="button"
        onClick={onSort}
        className={cn("focus-ring inline-flex items-center gap-1 rounded-sm hover:text-ink max-sm:min-h-10", align === "right" && "flex-row-reverse")}
      >
        {label}
        <Icon
          name="chevron-down"
          size={16}
          className={cn("transition-transform duration-fast", direction === "none" && "opacity-40", direction === "ascending" && "rotate-180")}
        />
      </button>
    </th>
  );
}
