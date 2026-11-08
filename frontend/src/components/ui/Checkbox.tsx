import { forwardRef, useId, type InputHTMLAttributes, type ReactNode } from "react";
import { cn } from "../../utils/cn";
import { Icon } from "./Icon";

type Props = Omit<InputHTMLAttributes<HTMLInputElement>, "type" | "children"> & {
  /** The label. It can hold a link, for example to the privacy notice. */
  label: ReactNode;
  error?: string;
};

/** A native checkbox, so keyboard, form submit and screen readers work, drawn as the Figma box. */
export const Checkbox = forwardRef<HTMLInputElement, Props>(function Checkbox(
  { label, error, className, id, disabled, ...rest },
  ref
) {
  const auto = useId();
  const boxId = id ?? auto;
  return (
    <div className={cn("flex flex-col gap-1", className)}>
      <label
        htmlFor={boxId}
        className={cn("flex items-start gap-[10px] text-body-s text-ink", disabled ? "cursor-not-allowed opacity-50" : "cursor-pointer")}
      >
        <span className="relative mt-[2px] flex h-5 w-5 shrink-0">
          <input
            ref={ref}
            id={boxId}
            type="checkbox"
            disabled={disabled}
            aria-invalid={error ? true : undefined}
            aria-describedby={error ? `${boxId}-note` : undefined}
            className="peer absolute inset-0 m-0 h-full w-full cursor-pointer opacity-0 disabled:cursor-not-allowed"
            {...rest}
          />
          <span
            aria-hidden="true"
            className={cn(
              "pointer-events-none flex h-5 w-5 items-center justify-center rounded-[6px] border-[1.5px] bg-raised text-ink-on-action",
              "transition-colors duration-fast ease-out",
              error ? "border-status-danger" : "border-line-strong",
              "peer-checked:border-action peer-checked:bg-action",
              "peer-focus-visible:outline peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-[var(--color-focus-ring)]",
              "[&>svg]:opacity-0 peer-checked:[&>svg]:opacity-100"
            )}
          >
            <Icon name="check" size={14} strokeWidth={3} />
          </span>
        </span>
        <span>{label}</span>
      </label>
      {error && (
        <p id={`${boxId}-note`} role="alert" className="pl-[30px] text-label-s text-status-danger">
          {error}
        </p>
      )}
    </div>
  );
});
