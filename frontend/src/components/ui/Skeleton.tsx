import { cn } from "../../utils/cn";

/** A placeholder block while content loads. Pulses unless the user prefers reduced motion. */
export function Skeleton({ className }: { className?: string }) {
  return <div aria-hidden="true" className={cn("animate-pulse rounded-lg bg-overlay motion-reduce:animate-none", className)} />;
}

/** A set of skeleton lines for a loading card or list. Announced once as "Loading". */
export function SkeletonLines({ lines = 3, className }: { lines?: number; className?: string }) {
  return (
    <div role="status" aria-label="Loading" className={cn("flex flex-col gap-ds-xs", className)}>
      {Array.from({ length: lines }, (_, i) => (
        <Skeleton key={i} className={cn("h-4", i === lines - 1 ? "w-2/3" : "w-full")} />
      ))}
    </div>
  );
}
