import { useId } from "react";
import { IconButton } from "../../../components/ui/Button";
import { SHORTCUTS } from "./constants";

type Props = { open: boolean; onToggle: () => void; staff: boolean };

/** The "?" button and the list of keys. An interviewer only has the "?" key itself. */
export function ShortcutHelp({ open, onToggle, staff }: Props) {
  const id = useId();
  const keys = staff ? SHORTCUTS : SHORTCUTS.filter(([key]) => key === "?");
  return (
    <div className="relative">
      <IconButton
        icon="info"
        aria-label="Keyboard shortcuts"
        aria-expanded={open}
        aria-controls={id}
        onClick={onToggle}
      />
      {open && (
        <div
          id={id}
          role="note"
          aria-label="Keyboard shortcuts"
          className="glass-card absolute right-0 top-12 z-20 w-72 max-w-[calc(100vw-48px)] p-ds-md shadow-panel"
        >
          <h3 className="mb-ds-xs text-label-m text-ink">Keyboard shortcuts</h3>
          <dl className="m-0 flex flex-col gap-2">
            {keys.map(([key, text]) => (
              <div key={key} className="flex items-center gap-ds-xs">
                <dt>
                  <kbd className="inline-flex h-7 min-w-7 items-center justify-center rounded-md border border-line-strong bg-overlay px-1 font-mono text-mono-s">
                    {key}
                  </kbd>
                </dt>
                <dd className="m-0 text-body-s text-ink-secondary">{text}</dd>
              </div>
            ))}
          </dl>
        </div>
      )}
    </div>
  );
}
