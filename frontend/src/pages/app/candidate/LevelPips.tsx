import { Badge } from "../../../components/ui/Badge";
import { cn } from "../../../utils/cn";

const PIPS = [1, 2, 3, 4, 5] as const;

/** True when the dimension has a level a person can read. A level of 0 and a missing level both
 *  mean the CV and the checks gave too little evidence to score it. */
export function hasLevel(level: number | null | undefined): level is number {
  return level != null && level >= 1;
}

/** A level as five pips (Figma "Dimension score"). With no level it says Insufficient evidence in
 *  neutral grey: missing evidence is not a low score, so it is never drawn as one pip or as red. */
export function LevelPips({ level, className }: { level: number | null | undefined; className?: string }) {
  if (!hasLevel(level)) {
    return (
      <Badge tone="neutral" className={cn("shrink-0", className)}>
        Insufficient evidence
      </Badge>
    );
  }
  const shown = Math.min(5, Math.round(level));
  return (
    <span role="img" aria-label={`Level ${shown} of 5`} className={cn("flex shrink-0 gap-1", className)}>
      {PIPS.map((n) => (
        <span key={n} data-pip={n <= shown ? "on" : "off"} className={cn("h-2 w-5 rounded-[4px]", n <= shown ? "bg-accent" : "bg-line-strong")} />
      ))}
    </span>
  );
}
