import { cn } from "../../../utils/cn";

/** Where the band and the fit sit on the 0 to 100 track. The band is at least 1% wide so a very
 *  narrow range is still visible. Same maths as the ranking tab's bar. */
export function bandGeometry(fit: number, band: readonly [number, number]) {
  const [low, high] = band;
  return { left: `${low}%`, width: `${Math.max(high - low, 1)}%`, fit: `${fit}%` };
}

type Props = { fit: number; band: readonly [number, number]; className?: string };

/** The plausible range of a fit score (Figma "Why ranked here"): a track with the range
 *  highlighted and a dot at the score. */
export function BandBar({ fit, band, className }: Props) {
  const [low, high] = band;
  const g = bandGeometry(fit, band);
  return (
    <span
      role="img"
      aria-label={`Fit ${Math.round(fit)}, plausible range ${Math.round(low)} to ${Math.round(high)}`}
      className={cn("relative block h-2 w-full overflow-visible rounded-full bg-line-strong", className)}
    >
      <span data-band className="absolute inset-y-0 rounded-full bg-accent" style={{ left: g.left, width: g.width }} />
      <span
        data-fit
        className="absolute top-1/2 h-3 w-3 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-white bg-ink"
        style={{ left: g.fit }}
      />
    </span>
  );
}
