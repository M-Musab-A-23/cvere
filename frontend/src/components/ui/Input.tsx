import { forwardRef, useId, type InputHTMLAttributes, type ReactNode } from "react";
import { cn } from "../../utils/cn";

/** Label, control and helper or error line shared by the text controls. */
export function FieldShell({
  id,
  label,
  helper,
  error,
  disabled,
  className,
  children,
}: {
  id: string;
  label?: string;
  helper?: string;
  error?: string;
  disabled?: boolean;
  className?: string;
  children: ReactNode;
}) {
  return (
    <div className={cn("flex flex-col gap-ds-xs", disabled && "opacity-50", className)}>
      {label && (
        <label htmlFor={id} className="text-label-m text-ink">
          {label}
        </label>
      )}
      {children}
      {(error || helper) && (
        <p
          id={`${id}-note`}
          role={error ? "alert" : undefined}
          className={cn("text-label-s", error ? "text-status-danger" : "text-ink-muted")}
        >
          {error ?? helper}
        </p>
      )}
    </div>
  );
}

/** Border classes for the four field states: default, focus, error, disabled. */
export function fieldBorder(error?: string) {
  return cn(
    "rounded-[12px] border bg-raised transition-colors duration-fast ease-out",
    error
      ? "border-status-danger focus-within:shadow-[0_0_0_1px_var(--color-status-danger)]"
      : "border-line-strong focus-within:border-focus focus-within:shadow-[0_0_0_1px_var(--color-focus-ring)]"
  );
}

type Props = InputHTMLAttributes<HTMLInputElement> & {
  label: string;
  helper?: string;
  /** Shown in place of the helper, in the danger colour, and announced to screen readers. */
  error?: string;
  /** Sits inside the field at the end, for example a show or hide button. */
  trailing?: ReactNode;
};

export const Input = forwardRef<HTMLInputElement, Props>(function Input(
  { label, helper, error, trailing, className, id, disabled, ...rest },
  ref
) {
  const auto = useId();
  const inputId = id ?? auto;
  return (
    <FieldShell id={inputId} label={label} helper={helper} error={error} disabled={disabled} className={className}>
      <div className={cn(fieldBorder(error), "flex items-center overflow-hidden px-[14px] py-ds-sm")}>
        <input
          ref={ref}
          id={inputId}
          disabled={disabled}
          aria-invalid={error ? true : undefined}
          aria-describedby={error || helper ? `${inputId}-note` : undefined}
          className="w-full min-w-0 border-0 bg-transparent p-0 text-body-s text-ink outline-none placeholder:text-ink-subtle disabled:cursor-not-allowed"
          {...rest}
        />
        {trailing}
      </div>
    </FieldShell>
  );
});
