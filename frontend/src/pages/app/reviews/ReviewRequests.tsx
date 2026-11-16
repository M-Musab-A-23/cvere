import { useState } from "react";
import { api } from "../../../api.js";
import { useRefreshCounts } from "../../../components/app/DashboardData";
import { PageError } from "../../../components/app/PageError";
import { PageHeader } from "../../../components/app/PageHeader";
import { EmptyState } from "../../../components/ui/EmptyState";
import { Segmented } from "../../../components/ui/Segmented";
import { Skeleton } from "../../../components/ui/Skeleton";
import { useToast } from "../../../components/ui/Toast";
import useLoad from "../../../utils/useLoad.js";
import { ReviewCard, type ReviewRequest } from "./ReviewCard";

type Filter = "open" | "all";

/** /app/reviews (staff): candidates' requests for a human review of a decision. */
export default function ReviewRequests() {
  const [filter, setFilter] = useState<Filter>("open");
  const { data, error, loading, reload, retry } = useLoad<ReviewRequest[]>(() => api.reviewRequests(filter) as Promise<ReviewRequest[]>, [filter]);
  const toast = useToast();
  const refreshCounts = useRefreshCounts();

  async function resolve(item: ReviewRequest, outcome: "upheld" | "changed", response: string) {
    await api.resolveReview(item.id, outcome, response);
    toast.show({ message: `Review request for ${item.label} resolved` });
    reload();
    refreshCounts();
  }

  let body;
  if (loading && !data) {
    body = (
      <div role="status" aria-label="Loading review requests" className="flex flex-col gap-ds-md">
        <Skeleton className="h-40 w-full" />
        <Skeleton className="h-40 w-full" />
      </div>
    );
  } else if (!data) {
    body = <PageError title="The review requests could not be loaded" message={error?.message} onRetry={retry} />;
  } else if (data.length === 0) {
    body = (
      <EmptyState title="No review requests" icon="flag">
        When a candidate asks for a human review, it appears here.
      </EmptyState>
    );
  } else {
    body = (
      <div className="flex min-w-0 flex-col gap-ds-md">
        {data.map((item) => (
          <ReviewCard key={`${item.id}-${item.status}`} item={item} onResolve={(outcome, response) => resolve(item, outcome, response)} />
        ))}
      </div>
    );
  }

  return (
    <div className="flex min-w-0 flex-col gap-ds-md">
      <PageHeader
        overline="Decisions"
        title="Review requests"
        description="A person reads each request and answers the candidate."
        actions={
          <Segmented
            aria-label="Which requests"
            options={[
              { value: "open", label: "Open" },
              { value: "all", label: "All" },
            ]}
            value={filter}
            onChange={setFilter}
          />
        }
      />
      {body}
    </div>
  );
}
