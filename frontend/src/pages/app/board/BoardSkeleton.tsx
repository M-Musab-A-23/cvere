import { Skeleton } from "../../../components/ui/Skeleton";

/** The board's shape while it loads: a few lanes, each with a header and placeholder cards. The
 *  real lanes are not known until the server answers, so the count is a guess of four. */
export function BoardSkeleton({ lanes = 4 }: { lanes?: number }) {
  return (
    <div role="status" aria-label="Loading the board" className="flex min-h-0 flex-1 gap-ds-sm overflow-hidden">
      {Array.from({ length: lanes }, (_, lane) => (
        <div
          key={lane}
          data-testid="lane-skeleton"
          className="flex min-w-[232px] flex-1 basis-[232px] flex-col gap-ds-xs rounded-card border border-line-subtle bg-overlay p-[10px]"
        >
          <Skeleton className="h-5 w-24" />
          {Array.from({ length: lane % 2 === 0 ? 3 : 2 }, (_, i) => (
            <Skeleton key={i} className="h-[132px] !rounded-card" />
          ))}
        </div>
      ))}
    </div>
  );
}
