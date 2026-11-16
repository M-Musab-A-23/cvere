import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { cn } from "../../utils/cn";

type Props = {
  /** The name of the region, so a keyboard user knows what they can scroll. */
  label: string;
  children: ReactNode;
  className?: string;
};

type Edges = { start: boolean; end: boolean };

/** Which edges have more content past them. */
export function edgesOf(el: Pick<HTMLElement, "scrollLeft" | "scrollWidth" | "clientWidth">): Edges {
  const max = el.scrollWidth - el.clientWidth;
  return { start: el.scrollLeft > 1, end: max > 1 && el.scrollLeft < max - 1 };
}

const FADE = 24;

/** A container that scrolls sideways inside itself, so the page never does. It can be focused and
 *  scrolled with the arrow keys, and an edge fades where more content is hidden. */
export function ScrollArea({ label, children, className }: Props) {
  const ref = useRef<HTMLDivElement>(null);
  const [edges, setEdges] = useState<Edges>({ start: false, end: false });
  const measure = useCallback(() => {
    if (ref.current) setEdges(edgesOf(ref.current));
  }, []);

  useEffect(() => {
    const el = ref.current;
    if (!el) return undefined;
    measure();
    if (typeof ResizeObserver === "undefined") return undefined;
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    return () => observer.disconnect();
  }, [measure]);

  const mask =
    edges.start || edges.end
      ? `linear-gradient(to right, ${edges.start ? "transparent" : "#000"} 0, #000 ${edges.start ? FADE : 0}px, #000 calc(100% - ${edges.end ? FADE : 0}px), ${edges.end ? "transparent" : "#000"} 100%)`
      : undefined;

  return (
    <div
      ref={ref}
      role="region"
      aria-label={label}
      tabIndex={0}
      onScroll={measure}
      data-fade-start={edges.start || undefined}
      data-fade-end={edges.end || undefined}
      style={mask ? { maskImage: mask, WebkitMaskImage: mask } : undefined}
      className={cn("focus-ring overflow-x-auto", className)}
    >
      {children}
    </div>
  );
}
