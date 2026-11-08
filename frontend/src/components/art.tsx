// Decorative shapes for illustrations, drawn as inline SVG in the design-system colours. They take
// their colour from the text colour of where they sit (currentColor), so a class such as
// text-accent or text-line-strong sets it. All are hidden from assistive technology: the words
// beside an illustration say the same thing.
import { useId } from "react";
import { cn } from "../utils/cn";

/** A soft round glow, drawn as a radial gradient that fades to nothing. Behind content only. */
export function Glow({ className, strength = 0.35 }: { className?: string; strength?: number }) {
  const id = useId();
  return (
    <svg aria-hidden="true" focusable="false" viewBox="0 0 100 100" preserveAspectRatio="none" className={cn("pointer-events-none", className)}>
      <defs>
        <radialGradient id={id}>
          <stop offset="0" stopColor="currentColor" stopOpacity={strength} />
          <stop offset="1" stopColor="currentColor" stopOpacity="0" />
        </radialGradient>
      </defs>
      <circle cx="50" cy="50" r="50" fill={`url(#${id})`} />
    </svg>
  );
}

/** The ruled lines of a document. `rows` are line lengths as a share of the width. */
export function DocLines({ rows, className, gap = 18, thickness = 8 }: { rows: number[]; className?: string; gap?: number; thickness?: number }) {
  const height = rows.length * gap - (gap - thickness);
  return (
    <svg aria-hidden="true" focusable="false" viewBox={`0 0 100 ${height}`} preserveAspectRatio="none" className={cn("block w-full", className)} style={{ height }}>
      {rows.map((w, i) => (
        <rect key={i} x="0" y={i * gap} width={w} height={thickness} rx={thickness / 2} fill="currentColor" />
      ))}
    </svg>
  );
}

/** A thin arrow pointing right. */
export function ArrowArt({ length = 28, className }: { length?: number; className?: string }) {
  return (
    <svg aria-hidden="true" focusable="false" width={length} height="14" viewBox={`0 0 ${length} 14`} fill="none" className={cn("shrink-0", className)}>
      <path
        d={`M0 7h${length - 2}M${length - 8} 1l6 6-6 6`}
        stroke="currentColor"
        strokeWidth="1.75"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

/** Two dashed rings that orbit the claims. */
export function Orbits({ className }: { className?: string }) {
  return (
    <svg aria-hidden="true" focusable="false" width="560" height="560" viewBox="0 0 560 560" fill="none" className={className}>
      <ellipse cx="280" cy="280" rx="270" ry="120" stroke="currentColor" strokeOpacity="0.18" strokeDasharray="2 6" transform="rotate(-8 280 280)" />
      <ellipse cx="280" cy="280" rx="200" ry="270" stroke="currentColor" strokeOpacity="0.14" strokeDasharray="2 6" transform="rotate(14 280 280)" />
    </svg>
  );
}

/** The magnifying ring that marks the agent reading a claim. */
export function LensRing({ className }: { className?: string }) {
  return (
    <svg aria-hidden="true" focusable="false" viewBox="0 0 100 100" className={className}>
      <circle cx="50" cy="50" r="48" fill="currentColor" fillOpacity="0.1" />
      <circle cx="50" cy="50" r="48" fill="none" stroke="currentColor" strokeWidth="2" />
    </svg>
  );
}

/** A score band on a track: the track is the full range, the band the uncertainty around a score. */
export function BandArt({ from, to, className, bandClassName }: { from: number; to: number; className?: string; bandClassName?: string }) {
  return (
    <svg aria-hidden="true" focusable="false" viewBox="0 0 100 8" preserveAspectRatio="none" className={cn("block h-2 w-full", className)}>
      <rect width="100" height="8" rx="4" fill="currentColor" />
      <rect x={from} width={Math.max(2, to - from)} height="8" rx="4" className={bandClassName} fill="currentColor" />
    </svg>
  );
}

/** Five level pips, the first `level` filled. */
export function PipsArt({ level, className, filledClassName }: { level: number; className?: string; filledClassName?: string }) {
  return (
    <svg aria-hidden="true" focusable="false" width="130" height="8" viewBox="0 0 130 8" className={cn("shrink-0", className)}>
      {[0, 1, 2, 3, 4].map((i) => (
        <rect key={i} x={i * 27} width="22" height="8" rx="4" className={i < level ? filledClassName : undefined} fill="currentColor" />
      ))}
    </svg>
  );
}
