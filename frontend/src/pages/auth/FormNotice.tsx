import type { ReactNode } from "react";
import { Icon, type IconName } from "../../components/ui";
import { cn } from "../../utils/cn";

type Tone = "error" | "info" | "success";

const tones: Record<Tone, { box: string; icon: string; name: IconName }> = {
  error: { box: "border-tint-danger-border bg-tint-danger-bg", icon: "text-status-danger", name: "alert-triangle" },
  info: { box: "border-tint-info-border bg-tint-info-bg", icon: "text-status-info", name: "info" },
  success: { box: "border-tint-success-border bg-tint-success-bg", icon: "text-status-success", name: "check-circle" },
};

/** A message inside a form. Errors are announced at once (role alert); the others politely. */
export function FormNotice({ tone, children, className }: { tone: Tone; children: ReactNode; className?: string }) {
  const t = tones[tone];
  return (
    <div
      role={tone === "error" ? "alert" : "status"}
      className={cn("flex items-start gap-[10px] rounded-[12px] border px-[14px] py-[10px] text-body-s text-ink", t.box, className)}
    >
      <Icon name={t.name} size={16} className={cn("mt-[3px] shrink-0", t.icon)} />
      <div className="min-w-0 flex-1">{children}</div>
    </div>
  );
}
