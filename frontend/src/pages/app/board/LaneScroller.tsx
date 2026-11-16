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
    </div>
  );
}
