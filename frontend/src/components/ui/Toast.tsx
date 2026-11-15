import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { createContext, useCallback, useContext, useMemo, useRef, useState, type ReactNode } from "react";
import { duration, ease } from "../../motion";
import { Icon } from "./Icon";

type ToastInput = {
  message: string;
  /** Success is the default. Danger is for a change that was not made. */
  tone?: "success" | "danger";
  /** An action shown at the right, for example "Undo". */
  actionLabel?: string;
  onAction?: () => void;
};

/** One toast: a dark pill with a success tick (or a warning sign for danger), the message and an optional action. */
export function Toast({ message, tone = "success", actionLabel, onAction }: ToastInput) {
  return (
    <div className="flex items-center gap-[10px] rounded-full bg-[#0b1324] py-ds-sm pl-[14px] pr-[18px] text-white shadow-panel">
      <span
        className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-[#0b1324] ${tone === "danger" ? "bg-[#fca5a5]" : "bg-[#4ade9b]"}`}
      >
        <Icon name={tone === "danger" ? "alert-triangle" : "check"} size={16} />
      </span>
      <p className="text-label-m">{message}</p>
      {actionLabel && (
        <button
          type="button"
          onClick={onAction}
          className="focus-ring rounded-sm text-label-m text-[#38bdf8] hover:text-[#7dd3fc]"
        >
          {actionLabel}
        </button>
      )}
    </div>
  );
}

type Item = ToastInput & { id: number };
const Ctx = createContext<{ show: (t: ToastInput) => void } | null>(null);

export function useToast() {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useToast must be used inside ToastProvider");
  return ctx;
}

const LIFETIME_MS = 6000;

/** Shows toasts at the bottom of the screen in a polite live region, and removes each after a few
 *  seconds. Using the action dismisses the toast. */
export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<Item[]>([]);
  const next = useRef(1);
  const reduce = useReducedMotion();

  const dismiss = useCallback((id: number) => setItems((all) => all.filter((t) => t.id !== id)), []);
  const show = useCallback(
    (t: ToastInput) => {
      const id = next.current++;
      setItems((all) => [...all, { ...t, id }]);
      window.setTimeout(() => dismiss(id), LIFETIME_MS);
    },
    [dismiss]
  );
  const value = useMemo(() => ({ show }), [show]);

  return (
    <Ctx.Provider value={value}>
      {children}
      <div
        role="status"
        aria-live="polite"
        className="pointer-events-none fixed inset-x-0 bottom-6 z-50 flex flex-col items-center gap-2 px-4"
      >
        <AnimatePresence>
          {items.map((t) => (
            <motion.div
              key={t.id}
              className="pointer-events-auto"
              initial={reduce ? { opacity: 0 } : { opacity: 0, y: 16 }}
              animate={{ opacity: 1, y: 0, transition: { duration: duration.enter, ease: ease.out } }}
              exit={{ opacity: 0, transition: { duration: duration.base } }}
            >
              <Toast
                message={t.message}
                tone={t.tone}
                actionLabel={t.actionLabel}
                onAction={() => {
                  t.onAction?.();
                  dismiss(t.id);
                }}
              />
            </motion.div>
          ))}
        </AnimatePresence>
      </div>
    </Ctx.Provider>
  );
}
