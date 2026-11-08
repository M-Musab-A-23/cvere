import { forwardRef, useId, type TextareaHTMLAttributes } from "react";
import { cn } from "../../utils/cn";
import { FieldShell, fieldBorder } from "./Input";

type Props = TextareaHTMLAttributes<HTMLTextAreaElement> & {
  /** Visible label. Without one, pass `aria-label`. */
  label?: string;
  helper?: string;
  error?: string;
};

export const Textarea = forwardRef<HTMLTextAreaElement, Props>(function Textarea(
  { label, helper, error, className, id, disabled, rows = 3, ...rest },
  ref
) {
  const auto = useId();
  const areaId = id ?? auto;
  return (
    <FieldShell id={areaId} label={label} helper={helper} error={error} disabled={disabled} className={className}>
      <div className={cn(fieldBorder(error), "flex overflow-hidden px-[14px] py-ds-sm")}>
        <textarea
          ref={ref}
          id={areaId}
          rows={rows}
          disabled={disabled}
          aria-invalid={error ? true : undefined}
          aria-describedby={error || helper ? `${areaId}-note` : undefined}
          className="min-h-[72px] w-full resize-y border-0 bg-transparent p-0 text-body-s text-ink outline-none placeholder:text-ink-subtle disabled:cursor-not-allowed"
          {...rest}
        />
      </div>
    </FieldShell>
  );
});
