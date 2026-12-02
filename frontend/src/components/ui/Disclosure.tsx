import type { ReactNode } from "react";
import { cn } from "../../utils/cn";
import { Icon } from "./Icon";

type Props = {
  /** The line that opens and closes the content. */
  summary: string;
  children: ReactNode;
  defaultOpen?: boolean;
  className?: string;
};

/** Content a person can show and hide: a glass card whose whole first row is the control. It is a
 *  native <details>, so Enter and Space work and the open state is announced, but the browser's
 *  triangle is replaced by the design system's chevron, which turns when it opens. */
export function Disclosure({ summary, children, defaultOpen, className }: Props) {
  return (
    <details className={cn("group glass-card p-0", className)} open={defaultOpen}>
      <summary className="focus-ring flex min-h-[44px] cursor-pointer list-none items-center justify-between gap-ds-sm rounded-card px-ds-md py-ds-sm text-label-m text-ink hover:bg-overlay [&::-webkit-details-marker]:hidden">
        <span>{summary}</span>
        <Icon name="chevron-down" size={18} className="shrink-0 text-ink-secondary transition-transform duration-fast ease-out group-open:rotate-180 motion-reduce:transition-none" />
      </summary>
      <div className="px-ds-md pb-ds-md">{children}</div>
    </details>
  );
}
