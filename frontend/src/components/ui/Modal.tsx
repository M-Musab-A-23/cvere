import { useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { cn } from "../../utils/cn";
import { Button } from "./Button";
import { Callout } from "./Callout";
import { Icon } from "./Icon";
import { Textarea } from "./Textarea";

const FOCUSABLE =
  'a[href], button:not([disabled]), textarea:not([disabled]), input:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])';

type ModalProps = {
  open: boolean;
  title: string;
  onClose: () => void;
  children: ReactNode;
  className?: string;
};

/** A glass dialog. Traps focus, closes on Escape or a click on the backdrop, and returns focus to
 *  whatever opened it. */
export function Modal({ open, title, onClose, children, className }: ModalProps) {
  const titleId = useId();
  const panel = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const before = document.activeElement as HTMLElement | null;
    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    // The page behind the dialog cannot be reached by keyboard, pointer or screen reader while it is open.
    const root = document.getElementById("root");
    const blocks = root && panel.current && !root.contains(panel.current) && !root.hasAttribute("inert") ? root : null;
    blocks?.setAttribute("inert", "");
    const first = panel.current?.querySelector<HTMLElement>("[data-autofocus]") ?? panel.current?.querySelector<HTMLElement>(FOCUSABLE);
    first?.focus();
    return () => {
      document.body.style.overflow = overflow;
      blocks?.removeAttribute("inert");
      before?.focus?.();
    };
  }, [open]);

  if (!open) return null;

  const onKeyDown = (e: KeyboardEvent) => {
    if (e.key === "Escape") {
      e.stopPropagation();
      onClose();
      return;
    }
    if (e.key !== "Tab" || !panel.current) return;
    const items = Array.from(panel.current.querySelectorAll<HTMLElement>(FOCUSABLE));
    if (items.length === 0) return;
    const firstEl = items[0];
    const lastEl = items[items.length - 1];
    if (e.shiftKey && document.activeElement === firstEl) {
      e.preventDefault();
      lastEl.focus();
    } else if (!e.shiftKey && document.activeElement === lastEl) {
      e.preventDefault();
      firstEl.focus();
    }
  };

  return createPortal(
    <div
      className="ds fixed inset-0 z-50 flex items-center justify-center bg-[#030d1f99] p-ds-md"
      onMouseDown={(e) => e.target === e.currentTarget && onClose()}
    >
      <div
        ref={panel}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        onKeyDown={onKeyDown}
        className={cn(
          "glass-card flex max-h-full w-full max-w-[460px] flex-col gap-ds-md overflow-y-auto !rounded-panel p-ds-lg shadow-panel",
          className
        )}
      >
        <div className="flex items-center justify-between gap-ds-sm">
          <h2 id={titleId} className="text-h4 text-ink">
            {title}
          </h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close"
            className="focus-ring inline-flex items-center justify-center rounded-sm p-1 text-ink-muted hover:text-ink max-sm:min-h-10 max-sm:min-w-10"
          >
            <Icon name="x" size={18} />
          </button>
        </div>
        {children}
      </div>
    </div>,
    document.body
  );
}

type ReasonProps = {
  open: boolean;
  title: string;
  /** The warning shown above the field, for example that this goes against the suggestion. */
  warning?: { title: string; body: string };
  /** Minimum length of the reason, counted after trimming. */
  minLength?: number;
  confirmLabel: string;
  onConfirm: (reason: string) => void;
  onCancel: () => void;
  /** True while the action is being saved. */
  busy?: boolean;
  /** An error from saving, shown above the buttons. */
  error?: string;
};

/** The "reason required" dialog. The confirm button stays disabled until the reason is long
 *  enough, so a decision against the suggestion is never recorded without one. */
export function ReasonModal({
  open,
  title,
  warning,
  minLength = 10,
  confirmLabel,
  onConfirm,
  onCancel,
  busy,
  error,
}: ReasonProps) {
  const [reason, setReason] = useState("");
  const trimmed = reason.trim();
  const ok = trimmed.length >= minLength;

  useEffect(() => {
    if (!open) setReason("");
  }, [open]);

  return (
    <Modal open={open} title={title} onClose={onCancel}>
      {warning && (
        <Callout tone="warning" title={warning.title}>
          {warning.body}
        </Callout>
      )}
      <Textarea
        data-autofocus
        label="Reason"
        placeholder="Reason (required when you disagree with the suggestion)"
        value={reason}
        onChange={(e) => setReason(e.target.value)}
        helper={ok ? undefined : `At least ${minLength} characters. ${Math.max(0, minLength - trimmed.length)} to go.`}
      />
      {error && (
        <Callout tone="danger" title="Could not save" role="alert">
          {error}
        </Callout>
      )}
      <div className="flex justify-end gap-[10px]">
        <Button variant="ghost" onClick={onCancel} disabled={busy}>
          Cancel
        </Button>
        <Button onClick={() => onConfirm(trimmed)} disabled={!ok} loading={busy}>
          {confirmLabel}
        </Button>
      </div>
    </Modal>
  );
}
