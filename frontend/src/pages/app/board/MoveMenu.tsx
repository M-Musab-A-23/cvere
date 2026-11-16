import { useEffect, useId, useLayoutEffect, useRef, useState, type KeyboardEvent, type SyntheticEvent } from "react";
import { createPortal } from "react-dom";
import { Icon } from "../../../components/ui/Icon";
import { cn } from "../../../utils/cn";
import type { LaneChoice } from "./moves";

type Props = {
  /** The blinded code of the card, used in the labels. */
  label: string;
  choices: readonly LaneChoice[];
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** A lane was chosen. Only a lane the server allows can be. */
  onChoose: (laneKey: string) => void;
};

// Keep the pointer and key events of the menu away from the card, which would read them as the start
// of a drag (a React event also bubbles through a portal).
const contained = (e: SyntheticEvent) => e.stopPropagation();

/** The "Move to..." menu of a card: the same moves as dragging, for the keyboard, a screen reader
 *  and anyone who does not drag. A lane the server does not allow is listed but disabled. Escape
 *  closes the menu and returns focus to its button. */
export function MoveMenu({ label, choices, open, onOpenChange, onChoose }: Props) {
  const button = useRef<HTMLButtonElement>(null);
  const menu = useRef<HTMLDivElement>(null);
  const menuId = useId();
  const [at, setAt] = useState<{ top: number; left: number } | null>(null);

  // Nothing to choose from (an applied or decided candidate): no menu at all.
  const anyAllowed = choices.some((c) => c.allowed);
  const from = choices.find((c) => c.current)?.label ?? "here";

  useLayoutEffect(() => {
    if (!open || !button.current) return;
    const rect = button.current.getBoundingClientRect();
    const width = 220;
    setAt({ top: rect.bottom + 4, left: Math.max(8, Math.min(rect.right - width, window.innerWidth - width - 8)) });
  }, [open]);

  useEffect(() => {
    if (!open || !at) return;
    menu.current?.querySelector<HTMLElement>('[role="menuitem"]:not([aria-disabled="true"])')?.focus();
  }, [open, at]);

  useEffect(() => {
    if (!open) return;
    const away = (e: PointerEvent) => {
      const target = e.target as Node;
      if (!menu.current?.contains(target) && !button.current?.contains(target)) onOpenChange(false);
    };
    const close = () => onOpenChange(false);
    document.addEventListener("pointerdown", away);
    window.addEventListener("resize", close);
    window.addEventListener("scroll", close, true);
    return () => {
      document.removeEventListener("pointerdown", away);
      window.removeEventListener("resize", close);
      window.removeEventListener("scroll", close, true);
    };
  }, [open, onOpenChange]);

  if (!anyAllowed) return null;

  const items = () => Array.from(menu.current?.querySelectorAll<HTMLElement>('[role="menuitem"]:not([aria-disabled="true"])') ?? []);
  const onKeyDown = (e: KeyboardEvent) => {
    e.stopPropagation();
    const list = items();
    const index = list.indexOf(document.activeElement as HTMLElement);
    if (e.key === "Escape") {
      e.preventDefault();
      onOpenChange(false);
      button.current?.focus();
    } else if (e.key === "Tab") {
      onOpenChange(false);
    } else if (e.key === "ArrowDown") {
      e.preventDefault();
      list[(index + 1) % list.length]?.focus();
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      list[(index - 1 + list.length) % list.length]?.focus();
    } else if (e.key === "Home") {
      e.preventDefault();
      list[0]?.focus();
    } else if (e.key === "End") {
      e.preventDefault();
      list[list.length - 1]?.focus();
    }
  };

  return (
    <>
      <button
        ref={button}
        type="button"
        aria-label={`Move ${label} to...`}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={open ? menuId : undefined}
        onClick={() => onOpenChange(!open)}
        onPointerDown={contained}
        onMouseDown={contained}
        onTouchStart={contained}
        onKeyDown={(e) => e.stopPropagation()}
        className="focus-ring -mr-1 -mt-1 flex h-7 w-7 max-sm:h-10 max-sm:w-10 shrink-0 items-center justify-center rounded-full text-ink-muted transition-colors duration-fast ease-out hover:bg-overlay hover:text-ink"
      >
        <Icon name="more" size={16} />
      </button>
      {open &&
        at &&
        createPortal(
          <div
            ref={menu}
            id={menuId}
            role="menu"
            aria-label={`Move ${label} to`}
            onKeyDown={onKeyDown}
            onPointerDown={contained}
            onMouseDown={contained}
            onTouchStart={contained}
            style={{ top: at.top, left: at.left }}
            className="ds glass-card fixed z-50 flex w-[220px] flex-col gap-px !rounded-lg p-1 shadow-panel"
          >
            <p aria-hidden="true" className="px-3 py-1 text-label-s text-ink-muted">
              Move to...
            </p>
            {choices.map((choice) => {
              const state = choice.current ? "source" : choice.allowed ? "allowed" : "blocked";
              const noteId = `${menuId}-${choice.key}`;
              return (
                <button
                  key={choice.key}
                  type="button"
                  role="menuitem"
                  aria-label={choice.label}
                  aria-describedby={state === "allowed" ? undefined : noteId}
                  aria-disabled={!choice.allowed || undefined}
                  data-state={state}
                  tabIndex={-1}
                  onClick={() => {
                    if (!choice.allowed) return;
                    // Focus goes back to the button first, so a dialog that opens next returns here.
                    button.current?.focus();
                    onChoose(choice.key);
                  }}
                  className={cn(
                    "focus-ring flex flex-col items-start gap-px rounded-[8px] border-2 border-transparent px-3 py-2 text-left text-label-m",
                    // The same states as the lanes: allowed, active (under the pointer or the focus), blocked.
                    state === "allowed" && "border-dashed text-ink hover:border-solid hover:border-focus hover:bg-tint-accent-border focus:border-solid focus:border-focus focus:bg-tint-accent-border",
                    state === "source" && "text-ink",
                    state === "blocked" && "cursor-not-allowed text-ink-subtle opacity-[0.45]"
                  )}
                >
                  {choice.label}
                  {state === "source" && (
                    <span id={noteId} className="text-label-s text-ink-muted">
                      Current
                    </span>
                  )}
                  {state === "blocked" && (
                    <span id={noteId} className="flex items-center gap-1 text-label-s text-ink-secondary">
                      <Icon name="lock" size={16} className="shrink-0" />
                      Not allowed from {from}
                    </span>
                  )}
                </button>
              );
            })}
          </div>,
          document.body
        )}
    </>
  );
}
