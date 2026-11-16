import { useReducedMotion } from "motion/react";
import { Icon } from "../../../components/ui/Icon";
import { cn } from "../../../utils/cn";
import { useCallback, useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { scrollEdges, type Edges } from "./scrollEdges";

// The width of the soft fade on a side that has more lanes.
const FADE = 40;

/** The mask that fades the side or sides with more lanes out of sight. */
function fadeMask({ left, right }: Edges): string | undefined {
  if (!left && !right) return undefined;
  return `linear-gradient(to right, ${left ? `transparent, #000 ${FADE}px` : "#000, #000"}, ${right ? `#000 calc(100% - ${FADE}px), transparent` : "#000, #000"})`;
}

/** The scrolling row of lanes. Lanes wider than the panel scroll sideways (trackpad, Shift and the
 *  wheel, and the keyboard keep working), and a soft fade on a side says that more lanes are there. */
export function LaneScroller({ children }: { children: ReactNode }) {
  const scroller = useRef<HTMLDivElement>(null);
  const [edges, setEdges] = useState<Edges>({ left: false, right: false });

  const measure = useCallback(() => {
    const el = scroller.current;
    if (!el) return;
    const next = scrollEdges(el.scrollLeft, el.clientWidth, el.scrollWidth);
    setEdges((prev) => (prev.left === next.left && prev.right === next.right ? prev : next));
  }, []);

  useEffect(() => {
    measure();
    const el = scroller.current;
    window.addEventListener("resize", measure);
    const observer = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(measure);
    if (el) {
      observer?.observe(el);
      for (const child of Array.from(el.children)) observer?.observe(child);
    }
    return () => {
      window.removeEventListener("resize", measure);
      observer?.disconnect();
    };
  }, [measure]);

  const reduce = useReducedMotion();

  /** Scrolls the row by one lane and the gap beside it. */
  const scrollByLane = (direction: -1 | 1) => {
    const el = scroller.current;
    const lane = el?.firstElementChild as HTMLElement | null | undefined;
    if (!el || !lane) return;
    const gap = parseFloat(getComputedStyle(el).columnGap) || 0;
    el.scrollBy({ left: direction * (lane.offsetWidth + gap), behavior: reduce ? "auto" : "smooth" });
  };

  const mask = fadeMask(edges);
  const style: CSSProperties | undefined = mask ? { maskImage: mask, WebkitMaskImage: mask } : undefined;
  return (
    <div className="relative flex min-h-0 min-w-0 flex-1 flex-col">
      <div
        ref={scroller}
        role="region"
        aria-label="Pipeline lanes"
        tabIndex={0}
        onScroll={measure}
        data-more-left={edges.left || undefined}
        data-more-right={edges.right || undefined}
        style={style}
        className="focus-ring relative flex min-h-[max(360px,calc(100dvh-312px))] min-w-0 flex-1 gap-ds-sm overflow-x-auto pb-2 focus-visible:outline-offset-[-2px]"
      >
        {children}
      </div>
      {edges.left && <ScrollButton side="left" onClick={() => scrollByLane(-1)} />}
      {edges.right && <ScrollButton side="right" onClick={() => scrollByLane(1)} />}
    </div>
  );
}

/** A small round button at one edge of the lanes that scrolls by one lane. The row itself
 *  also scrolls with the arrow keys. */
function ScrollButton({ side, onClick }: { side: "left" | "right"; onClick: () => void }) {
  return (
    <button
      type="button"
      aria-label={`Scroll lanes ${side}`}
      onClick={onClick}
      className={cn(
        "focus-ring absolute top-1/2 z-10 flex h-8 w-8 max-sm:h-10 max-sm:w-10 -translate-y-1/2 items-center justify-center rounded-full border border-line-strong bg-raised text-ink shadow-card hover:bg-surface",
        "transition-colors duration-fast ease-out motion-reduce:transition-none",
        side === "left" ? "left-1" : "right-1"
      )}
    >
      <Icon name={side === "left" ? "chevron-left" : "chevron-right"} size={16} />
    </button>
  );
}
