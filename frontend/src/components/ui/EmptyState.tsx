import type { ReactNode } from "react";
import { cn } from "../../utils/cn";
import { Icon, type IconName } from "./Icon";

type Props = {
  title: string;
  children?: ReactNode;
  icon?: IconName;
  /** A call to action, usually a Button. */
  action?: ReactNode;
  className?: string;
};

/** Shown where a list or page has nothing to show yet. Say what to do next. */
export function EmptyState({ title, children, icon = "briefcase", action, className }: Props) {
  return (
    <div
      className={cn(
        "flex flex-col items-center gap-[10px] rounded-card border border-dashed border-line-subtle bg-glass px-ds-lg py-8 text-center",
        className
      )}
    >
      <span className="flex rounded-full bg-overlay p-3 text-ink-secondary">
        <Icon name={icon} size={24} />
      </span>
      <h3 className="text-h4 text-ink">{title}</h3>
      {children && <p className="max-w-[300px] text-body-s text-ink-muted">{children}</p>}
      {action}
    </div>
  );
}
