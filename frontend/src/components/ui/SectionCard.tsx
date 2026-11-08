import type { ReactNode } from "react";
import { cn } from "../../utils/cn";
import { Icon, type IconName } from "./Icon";

type Props = {
  /** Also the accessible name of the region. */
  title: string;
  /** "light" is a raised card for something the person must act on; "dark" is a quiet glass panel. */
  tone?: "light" | "dark";
  icon?: IconName;
  /** Content at the right of the heading, such as a badge. */
  aside?: ReactNode;
  /** A line under the heading. */
  subtitle?: ReactNode;
  children?: ReactNode;
  className?: string;
};

/** A titled section of a page. Used on the candidate status page. */
export function SectionCard({ title, tone = "dark", icon, aside, subtitle, children, className }: Props) {
  return (
    <section
      aria-label={title}
      className={cn(
        tone === "light" ? "glass-card" : "glass-panel",
        "flex flex-col gap-4 !rounded-[32px] p-6 sm:p-8",
        className
      )}
    >
      {icon && <Icon name={icon} size={22} className="text-accent" />}
      <div className="flex items-start justify-between gap-4">
        <div className="flex flex-col gap-1">
          <h2 className={tone === "light" ? "text-h3 text-ink" : "text-h4 text-ink"}>{title}</h2>
          {subtitle && <p className="text-body-s text-ink-muted">{subtitle}</p>}
        </div>
        {aside}
      </div>
      {children}
    </section>
  );
}
