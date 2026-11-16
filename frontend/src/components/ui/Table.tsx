import type { HTMLAttributes, KeyboardEvent, ReactNode, TdHTMLAttributes, ThHTMLAttributes } from "react";
import { cn } from "../../utils/cn";
import { ScrollArea } from "./ScrollArea";

/** A glass card holding a data table. It scrolls sideways inside itself on narrow screens, so the
 *  page never does. */
export function Table({ children, caption, className }: { children: ReactNode; caption?: string; className?: string }) {
  return (
    <div className={cn("glass-card overflow-hidden p-0", className)}>
      <ScrollArea label={caption ? `${caption}, scrolls sideways` : "Table, scrolls sideways"}>
        <table className="w-full min-w-[640px] border-collapse text-left">
          {caption && <caption className="sr-only">{caption}</caption>}
          {children}
        </table>
      </ScrollArea>
    </div>
  );
}

export function TableHeader({ children }: { children: ReactNode }) {
  return (
    <thead>
      <tr className="border-b border-line-subtle bg-overlay">{children}</tr>
    </thead>
  );
}

export function TableHeadCell({ className, ...rest }: ThHTMLAttributes<HTMLTableCellElement>) {
  return <th scope="col" className={cn("px-5 py-[10px] text-left text-label-s font-medium text-ink-muted", className)} {...rest} />;
}

export function TableBody({ children }: { children: ReactNode }) {
  return <tbody>{children}</tbody>;
}

type RowProps = HTMLAttributes<HTMLTableRowElement> & {
  /** Makes the whole row a keyboard-reachable action, for example opening a candidate. */
  onActivate?: () => void;
  /** Accessible name for an activatable row. */
  rowLabel?: string;
};

export function TableRow({ onActivate, rowLabel, className, ...rest }: RowProps) {
  const onKeyDown = (e: KeyboardEvent<HTMLTableRowElement>) => {
    if (onActivate && (e.key === "Enter" || e.key === " ") && e.target === e.currentTarget) {
      e.preventDefault();
      onActivate();
    }
  };
  return (
    <tr
      tabIndex={onActivate ? 0 : undefined}
      aria-label={onActivate ? rowLabel : undefined}
      onClick={onActivate}
      onKeyDown={onActivate ? onKeyDown : undefined}
      className={cn(
        "border-b border-line-subtle transition-colors duration-fast ease-out last:border-b-0",
        onActivate && "focus-ring cursor-pointer hover:bg-overlay",
        className
      )}
      {...rest}
    />
  );
}

export function TableCell({ className, ...rest }: TdHTMLAttributes<HTMLTableCellElement>) {
  return <td className={cn("px-5 py-[14px] align-middle text-body-s text-ink-secondary", className)} {...rest} />;
}
