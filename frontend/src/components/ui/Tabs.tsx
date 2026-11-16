import { motion } from "motion/react";
import { useId, useRef, type KeyboardEvent, type ReactNode } from "react";
import { cn } from "../../utils/cn";
import { usePillTransition } from "./usePillTransition";

export type TabItem<T extends string> = { id: T; label: string };

type Props<T extends string> = {
  tabs: TabItem<T>[];
  value: T;
  onChange: (id: T) => void;
  "aria-label": string;
  /** Prefix for the tab and panel ids. Pass the same value to each TabPanel. */
  idBase?: string;
  className?: string;
};

/** A pill tab bar. Arrow keys, Home and End move between tabs; the selected tab is a white pill
 *  that slides to the next one. */
export function Tabs<T extends string>({ tabs, value, onChange, idBase, className, ...rest }: Props<T>) {
  const auto = useId();
  const base = idBase ?? auto;
  const transition = usePillTransition();
  const refs = useRef<Array<HTMLButtonElement | null>>([]);

  const onKeyDown = (e: KeyboardEvent, index: number) => {
    let next = index;
    if (e.key === "ArrowRight") next = (index + 1) % tabs.length;
    else if (e.key === "ArrowLeft") next = (index - 1 + tabs.length) % tabs.length;
    else if (e.key === "Home") next = 0;
    else if (e.key === "End") next = tabs.length - 1;
    else return;
    e.preventDefault();
    onChange(tabs[next].id);
    refs.current[next]?.focus();
  };

  return (
    <div
      role="tablist"
      aria-label={rest["aria-label"]}
      className={cn("inline-flex max-w-full gap-1 overflow-x-auto rounded-full bg-overlay p-1", className)}
    >
      {tabs.map((t, i) => {
        const selected = t.id === value;
        return (
          <button
            key={t.id}
            ref={(el) => {
              refs.current[i] = el;
            }}
            type="button"
            role="tab"
            id={`${base}-tab-${t.id}`}
            aria-selected={selected}
            aria-controls={`${base}-panel-${t.id}`}
            tabIndex={selected ? 0 : -1}
            onClick={() => onChange(t.id)}
            onKeyDown={(e) => onKeyDown(e, i)}
            className={cn(
              "focus-ring relative shrink-0 whitespace-nowrap rounded-full px-4 py-2 text-label-m transition-colors duration-fast ease-out max-sm:min-h-10",
              selected ? "text-ink-on-action" : "text-ink-muted hover:text-ink"
            )}
          >
            {selected && (
              <motion.span
                layoutId={`${base}-tab-pill`}
                transition={transition}
                aria-hidden="true"
                className="absolute inset-0 rounded-full bg-action"
              />
            )}
            <span className="relative">{t.label}</span>
          </button>
        );
      })}
    </div>
  );
}

/** The content for one tab. Hidden (and out of the accessibility tree) unless it is selected. */
export function TabPanel({
  idBase,
  id,
  active,
  children,
  className,
}: {
  idBase: string;
  id: string;
  active: boolean;
  children: ReactNode;
  className?: string;
}) {
  return (
    <div
      role="tabpanel"
      id={`${idBase}-panel-${id}`}
      aria-labelledby={`${idBase}-tab-${id}`}
      hidden={!active}
      tabIndex={0}
      className={cn("focus-ring", className)}
    >
      {active ? children : null}
    </div>
  );
}
