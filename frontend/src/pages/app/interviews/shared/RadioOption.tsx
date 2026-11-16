import type { ReactNode } from "react";
import { cn } from "../../../../utils/cn";

type Props = {
  name: string;
  checked: boolean;
  onChange: () => void;
  /** The accessible name when the visible text is not enough. */
  label?: string;
  disabled?: boolean;
  children: ReactNode;
};

/** A native radio drawn as a selectable chip: the input stays in the page for the keyboard and
 *  screen readers, and the chip shows the focus ring and the chosen state. */
export function RadioOption({ name, checked, onChange, label, disabled, children }: Props) {
  return (
    <label
      className={cn(
        "relative flex min-h-10 cursor-pointer items-start gap-2 rounded-lg border px-ds-sm py-2 text-body-s text-ink transition-colors duration-fast",
        "has-[:focus-visible]:outline has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-focus",
        checked ? "border-accent bg-tint-accent-bg" : "border-line-subtle bg-glass hover:bg-overlay",
        disabled && "cursor-not-allowed opacity-60"
      )}
    >
      <input
        type="radio"
        name={name}
        checked={checked}
        onChange={onChange}
        disabled={disabled}
        aria-label={label}
        className="mt-[3px] h-4 w-4 shrink-0 accent-accent"
      />
      <span className="min-w-0">{children}</span>
    </label>
  );
}
