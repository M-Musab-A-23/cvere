import { cn } from "../../../utils/cn";
import { BAND_HIGH, BAND_LOW, SCALE_MAX, scalePosition } from "./fairnessFormat";

/** The impact ratio on a scale from 0 to 1.25, with the 0.8 to 1.25 band shaded and a mark at the
 *  ratio. Outside the band, the mark is a hollow diamond as well as a different colour, and the
 *  value says so in words, so colour is never the only signal. */
export function BandMarker({ ratio, outside }: { ratio: number | null | undefined; outside: boolean }) {
  if (ratio === null || ratio === undefined) return <span className="text-ink-muted">–</span>;
  const label = `Impact ratio ${ratio.toFixed(2)}, ${outside ? "outside" : "inside"} the ${BAND_LOW} to ${BAND_HIGH} band`;
  return (
    <span className="flex items-center gap-ds-xs">
      <span className={cn("w-10 text-right tabular-nums", outside ? "font-semibold text-status-warning" : "text-ink")}>{ratio.toFixed(2)}</span>
      <span role="img" aria-label={label} className="relative block h-3 w-28 shrink-0 rounded-full bg-line-subtle">
        <span
          data-band
          className="absolute inset-y-0 rounded-full bg-tint-success-bg ring-1 ring-tint-success-border"
          style={{ left: `${scalePosition(BAND_LOW)}%`, width: `${scalePosition(BAND_HIGH) - scalePosition(BAND_LOW)}%` }}
        />
        <span
          data-mark
          className={cn(
            "absolute top-1/2 h-3 w-3 -translate-x-1/2 -translate-y-1/2",
            outside ? "rotate-45 border-2 border-status-warning bg-transparent" : "rounded-full bg-ink"
          )}
          style={{ left: `${scalePosition(ratio)}%` }}
        />
      </span>
      <span className="sr-only">{outside ? "Outside the band" : "Inside the band"}</span>
    </span>
  );
}

/** The key for the impact ratio scale. */
export function BandLegend() {
  return (
    <ul aria-label="How to read the impact ratio scale" className="m-0 flex list-none flex-wrap gap-x-ds-md gap-y-1 p-0 text-label-s text-ink-muted">
      <li className="flex items-center gap-1">
        <span aria-hidden="true" className="inline-block h-3 w-6 rounded-full bg-tint-success-bg ring-1 ring-tint-success-border" />
        Band {BAND_LOW} to {BAND_HIGH}
      </li>
      <li className="flex items-center gap-1">
        <span aria-hidden="true" className="inline-block h-3 w-3 rounded-full bg-ink" />
        Ratio inside the band
      </li>
      <li className="flex items-center gap-1">
        <span aria-hidden="true" className="inline-block h-3 w-3 rotate-45 border-2 border-status-warning" />
        Ratio outside the band (flagged)
      </li>
      <li>Scale 0 to {SCALE_MAX}</li>
    </ul>
  );
}
