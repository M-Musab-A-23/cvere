import type { ReactNode } from "react";
import { cn } from "../../../utils/cn";

type Props = {
  /** The heading, and the accessible name of the section. */
  title: string;
  /** Content at the right of the heading, such as the fit score. */
  aside?: ReactNode;
  /** A line under the heading. */
  subtitle?: ReactNode;
  children?: ReactNode;
  className?: string;
};

/** A section of the candidate page: a glass card in the on-card colour mode, with a heading. */
export function Card({ title, aside, subtitle, children, className }: Props) {
  return (
    <section aria-label={title} className={cn("glass-card flex min-w-0 flex-col gap-ds-sm p-ds-lg", className)}>
      <div className="flex items-start justify-between gap-ds-sm">
        <div className="flex min-w-0 flex-col gap-1">
          <h2 className="text-h4 text-ink">{title}</h2>
          {subtitle && <p className="text-label-s text-ink-muted">{subtitle}</p>}
        </div>
        {aside}
      </div>
      {children}
    </section>
  );
}
