import { forwardRef, useEffect, useImperativeHandle, useRef, type InputHTMLAttributes } from "react";
import { cn } from "../../utils/cn";
import { Icon } from "./Icon";

type Props = Omit<InputHTMLAttributes<HTMLInputElement>, "type"> & {
  /** A letter, for example "K". Cmd or Ctrl plus that letter focuses the field, and the key
   *  combination is shown at the right ("Cmd K" on a Mac, "Ctrl K" elsewhere). */
  shortcut?: string;
  "aria-label": string;
};

/** The pill search field. */
export const Search = forwardRef<HTMLInputElement, Props>(function Search(
  { shortcut, className, ...rest },
  ref
) {
  const inner = useRef<HTMLInputElement>(null);
  useImperativeHandle(ref, () => inner.current as HTMLInputElement);

  const key = shortcut?.replace(/[^a-z0-9]/gi, "").toLowerCase();
  const isMac = typeof navigator !== "undefined" && /Mac|iPhone|iPad/.test(navigator.platform);
  const hint = key ? `${isMac ? "Cmd" : "Ctrl"} ${key.toUpperCase()}` : null;
  useEffect(() => {
    if (!key) return;
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === key) {
        e.preventDefault();
        inner.current?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [key]);

  return (
    <div
      role="search"
      className={cn(
        "flex h-11 items-center gap-[10px] rounded-full border border-line-subtle bg-raised px-[14px]",
        "transition-colors duration-fast ease-out focus-within:border-focus focus-within:shadow-[0_0_0_1px_var(--color-focus-ring)]",
        className
      )}
    >
      <Icon name="search" size={18} className="shrink-0 text-ink-muted" />
      <input
        ref={inner}
        type="search"
        className="min-w-0 flex-1 border-0 bg-transparent p-0 text-body-s text-ink outline-none placeholder:text-ink-subtle"
        {...rest}
      />
      {hint && (
        <kbd
          aria-hidden="true"
          className="hidden shrink-0 rounded-[6px] border border-line-strong px-[6px] py-[2px] font-mono text-mono-s text-ink-subtle sm:block"
        >
          {hint}
        </kbd>
      )}
    </div>
  );
});
