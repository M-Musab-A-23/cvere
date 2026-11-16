import { Skeleton } from "../../../components/ui/Skeleton";

/** The page's shape while the application and its assessment load. */
export function CandidateSkeleton() {
  return (
    <div role="status" aria-label="Loading the candidate" className="flex flex-col gap-ds-md">
      <Skeleton className="h-5 w-56" />
      <Skeleton className="h-10 w-80 max-w-full" />
      <Skeleton className="h-11 w-full max-w-[560px] !rounded-full" />
      <Skeleton className="h-64 w-full" />
    </div>
  );
}
