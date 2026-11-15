import { Skeleton } from "../../components/ui/Skeleton";

/** The page's shape while GET /api/dashboard is on its way. Announced once as "Loading". */
export function DashboardSkeleton() {
  return (
    <div role="status" aria-label="Loading the dashboard" className="flex flex-col gap-ds-md">
      <div className="grid grid-cols-1 gap-ds-md sm:grid-cols-2 xl:grid-cols-4">
        {Array.from({ length: 4 }, (_, i) => (
          <Skeleton key={i} className="h-[158px] !rounded-card" />
        ))}
      </div>
      <div className="grid grid-cols-1 gap-ds-md xl:grid-cols-[minmax(0,1fr)_380px]">
        <Skeleton className="h-[260px] !rounded-card" />
        <Skeleton className="h-[260px] !rounded-card" />
      </div>
      <div className="grid grid-cols-1 gap-ds-md xl:grid-cols-[minmax(0,1fr)_380px]">
        <Skeleton className="h-[300px] !rounded-card" />
        <Skeleton className="h-[300px] !rounded-card" />
      </div>
    </div>
  );
}
