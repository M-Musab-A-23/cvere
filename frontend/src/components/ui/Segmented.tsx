import { motion } from "motion/react";
import { useId, useRef, type KeyboardEvent } from "react";
import { cn } from "../../utils/cn";
import { usePillTransition } from "./usePillTransition";

type Option<T extends string> = { value: T; label: string };

type Props<T extends string> = {
  options: Option<T>[];
  value: T;
  onChange: (value: T) => void;
  "aria-label": string;
  className?: string;
};

/** A pill-shaped single choice, for example a time range. Arrow keys move the choice. */
export function Segmented<T extends string>({ options, value, onChange, className, ...rest }: Props<T>) {
  const group = useId();
  const transition = usePillTransition();
  const refs = useRef<Array<HTMLButtonElement | null>>([]);

  const move = (e: KeyboardEvent, index: number) => {
    const step = e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : e.key === "ArrowLeft" || e.key === "ArrowUp" ? -1 : 0;
    if (!step) return;
    e.preventDefault();
    const next = (index + step + options.length) % options.length;
    onChange(options[next].value);
    refs.current[next]?.focus();
  };

  return (
    <div
      role="radiogroup"
      aria-label={rest["aria-label"]}
      className={cn("inline-flex gap-1 rounded-full bg-overlay p-1", className)}
    >
      {options.map((o, i) => {
        const selected = o.value === value;
        return (
          <button
            key={o.value}
            ref={(el) => {
              refs.current[i] = el;
            }}
            type="button"
            role="radio"
            aria-checked={selected}
            tabIndex={selected ? 0 : -1}
            onClick={() => onChange(o.value)}
            onKeyDown={(e) => move(e, i)}
            className={cn(
              "focus-ring relative rounded-full px-[14px] py-[7px] text-label-s transition-colors duration-fast ease-out max-sm:min-h-10",
              selected ? "text-ink-on-action" : "text-ink-muted hover:text-ink"
            )}
          >
            {selected && (
              <motion.span
                layoutId={`${group}-pill`}
                transition={transition}
                className="absolute inset-0 rounded-full bg-action"
              />
            )}
            <span className="relative">{o.label}</span>
          </button>
        );
      })}
    </div>
  );
}
