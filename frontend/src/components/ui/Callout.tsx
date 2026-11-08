import type { ReactNode } from "react";
import { cn } from "../../utils/cn";
import { Icon, type IconName } from "./Icon";

export type CalloutTone = "info" | "warning" | "fairness" | "danger" | "success";

const tones: Record<CalloutTone, { box: string; icon: IconName; iconColor: string }> = {
  info: { box: "bg-tint-info-bg border-tint-info-border", icon: "info", iconColor: "text-status-info" },
  warning: {
    box: "bg-tint-warning-bg border-tint-warning-border",
    icon: "alert-triangle",
    iconColor: "text-status-warning",
  },
  fairness: { box: "bg-tint-accent-bg border-tint-accent-border", icon: "scale", iconColor: "text-accent" },
  success: {
    box: "bg-tint-success-bg border-tint-success-border",
    icon: "check-circle",
    iconColor: "text-status-success",
  },
  danger: {
    box: "bg-tint-danger-bg border-tint-danger-border",
    icon: "alert-triangle",
    iconColor: "text-status-danger",
  },
};

type Props = {
  tone?: CalloutTone;
  title: string;
  children?: ReactNode;
  /** Use "alert" for a message that must interrupt, such as a failed save. */
  role?: "note" | "alert" | "status";
  className?: string;
};

/** An inline message. Fairness is for blinding and bias notes; Danger for errors. */
export function Callout({ tone = "info", title, children, role, className }: Props) {
  const t = tones[tone];
  return (
    <div
      role={role}
      className={cn("flex items-start gap-ds-sm rounded-lg border px-ds-md py-[14px]", t.box, className)}
    >
      <Icon name={t.icon} size={18} className={cn("mt-px shrink-0", t.iconColor)} />
      <div className="flex min-w-0 flex-1 flex-col gap-[2px]">
        <p className="text-label-m text-ink">{title}</p>
        {children && <div className="text-body-s text-ink-secondary">{children}</div>}
      </div>
    </div>
  );
}
