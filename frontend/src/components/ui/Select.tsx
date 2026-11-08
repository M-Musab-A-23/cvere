import { forwardRef, useId, type SelectHTMLAttributes } from "react";
import { cn } from "../../utils/cn";
import { FieldShell, fieldBorder } from "./Input";
import { Icon } from "./Icon";

type Option = { value: string; label: string };

type Props = Omit<SelectHTMLAttributes<HTMLSelectElement>, "children"> & {
  /** Visible label. Without one, pass `aria-label`. */
  label?: string;
  helper?: string;
  error?: string;
  options: Option[];
};

/** A native select (so it works with the keyboard and screen readers) in the Figma style. */
export const Select = forwardRef<HTMLSelectElement, Props>(function Select(
  { label, helper, error, options, className, id, disabled, ...rest },
  ref
) {
  const auto = useId();
  const selectId = id ?? auto;
  return (
    <FieldShell id={selectId} label={label} helper={helper} error={error} disabled={disabled} className={className}>
      <div className={cn(fieldBorder(error), "relative flex h-11 items-center")}>
        <select
          ref={ref}
          id={selectId}
          disabled={disabled}
          aria-invalid={error ? true : undefined}
          aria-describedby={error || helper ? `${selectId}-note` : undefined}
          className="h-full w-full cursor-pointer appearance-none rounded-[12px] border-0 bg-transparent py-0 pl-[14px] pr-10 text-body-s text-ink outline-none disabled:cursor-not-allowed"
          {...rest}
        >
          {options.map((o) => (
            <option key={o.value} value={o.value} className="text-[#0b1324]">
              {o.label}
            </option>
          ))}
        </select>
        <Icon name="chevron-down" size={18} className="pointer-events-none absolute right-[14px] text-ink-muted" />
      </div>
    </FieldShell>
  );
});
