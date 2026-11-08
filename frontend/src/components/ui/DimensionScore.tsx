import { cn } from "../../utils/cn";
import { Badge } from "./Badge";

export type Level = 1 | 2 | 3 | 4 | 5;

type Props = {
  dimension: string;
  /** For example "Weight 22% · cites EXP-0, PROJ-1". */
  meta?: string;
  /** 1 to 5, or null when the CV and checks give too little evidence to score this dimension. */
  level: Level | null;
  className?: string;
};

/** A rubric dimension with a five-pip level. With no level it says "Insufficient evidence" in
 *  neutral grey: missing evidence is not a low score. */
export function DimensionScore({ dimension, meta, level, className }: Props) {
  return (
    <div className={cn("glass-card flex items-center justify-between gap-ds-md px-5 py-[14px]", className)}>
      <div className="flex min-w-0 flex-col gap-[2px]">
        <p className="text-label-m text-ink">{dimension}</p>
        {meta && <p className="text-label-s text-ink-muted">{meta}</p>}
      </div>
      {level === null ? (
        <Badge tone="neutral" className="shrink-0">
          Insufficient evidence
        </Badge>
      ) : (
        <div role="img" aria-label={`Level ${level} of 5`} className="flex shrink-0 gap-1">
          {([1, 2, 3, 4, 5] as const).map((n) => (
            <span
              key={n}
              className={cn("h-2 w-5 rounded-[4px]", n <= level ? "bg-accent" : "bg-line-strong")}
            />
          ))}
        </div>
      )}
    </div>
  );
}
