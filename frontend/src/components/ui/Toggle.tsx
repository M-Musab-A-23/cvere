import { useId } from "react";
import { cn } from "../../utils/cn";

type Props = {
  checked: boolean;
  onChange: (checked: boolean) => void;
  /** Visible label next to the switch. Without one, pass `aria-label`. */
  label?: string;
  "aria-label"?: string;
  disabled?: boolean;
  className?: string;
};

/** The 40 by 24 switch. Off is a faint track with a white knob; on is the sky track. */
export function Toggle({ checked, onChange, label, disabled, className, ...rest }: Props) {
  const labelId = useId();
  return (
    <span className={cn("inline-flex items-center gap-[10px]", className)}>
      <button
        type="button"
        role="switch"
        aria-checked={checked}
        aria-labelledby={label ? labelId : undefined}
        aria-label={label ? undefined : rest["aria-label"]}
        disabled={disabled}
        onClick={() => onChange(!checked)}
        className={cn(
          "focus-ring relative h-6 w-10 shrink-0 rounded-full transition-colors duration-fast ease-out",
          "disabled:cursor-not-allowed disabled:opacity-50",
          checked ? "bg-nav-active" : "bg-overlay"
        )}
      >
        <span
          aria-hidden="true"
          className={cn(
            "absolute left-[3px] top-[3px] h-[18px] w-[18px] rounded-full bg-white transition-transform duration-fast ease-out",
            checked && "translate-x-4"
          )}
        />
      </button>
      {label && (
        <span id={labelId} className="text-body-s text-ink">
          {label}
        </span>
      )}
    </span>
  );
}
