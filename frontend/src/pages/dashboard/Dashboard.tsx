import { useState } from "react";
import { api } from "../../api.js";
import { useAuth } from "../../auth/AuthContext.jsx";
import { useDashboardData } from "../../components/app/DashboardData";
import { AttentionList } from "./AttentionList";
import { DashboardEmpty } from "./DashboardEmpty";
import { DashboardError } from "./DashboardError";
import { DashboardHeader } from "./DashboardHeader";
import { DashboardSkeleton } from "./DashboardSkeleton";
import { ModelCard } from "./ModelCard";
import { OpenJobs } from "./OpenJobs";
import { PipelineCard } from "./PipelineCard";
import { StatCards } from "./StatCards";
import { attentionCount } from "./helpers";

const SIDE = "grid grid-cols-1 items-start gap-ds-md xl:grid-cols-[minmax(0,1fr)_380px]";

/** The staff dashboard: what is open, where candidates are, and what needs a person. */
export default function Dashboard() {
  const { user } = useAuth();
  const { data, error, loading, reload, retry: retryLoad } = useDashboardData();
  const [retrying, setRetrying] = useState<number | null>(null);
  const [retryError, setRetryError] = useState<string | null>(null);

  async function retry(jobId: number) {
    setRetryError(null);
    setRetrying(jobId);
    try {
      await api.retryJob(jobId);
      reload();
    } catch (err) {
      setRetryError((err as Error).message);
    } finally {
      setRetrying(null);
    }
  }

  const header = <DashboardHeader fullName={user?.full_name ?? ""} attention={data ? attentionCount(data.attention) : null} />;
  if (!data) {
    return (
      <div className="flex flex-col gap-ds-md">
        {header}
        {error && !loading ? <DashboardError message={error.message} onRetry={retryLoad} /> : <DashboardSkeleton />}
      </div>
    );
  }
  if (data.jobs.length === 0 && attentionCount(data.attention) === 0) {
    return (
      <div className="flex flex-col gap-ds-md">
        {header}
        <DashboardEmpty />
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-ds-md">
      {header}
      <StatCards data={data} />
      <div className={SIDE}>
        <OpenJobs jobs={data.jobs} />
        <PipelineCard jobs={data.jobs} />
      </div>
      <div className={SIDE}>
        <AttentionList
          attention={data.attention}
          isAdmin={user?.role === "admin"}
          onRetry={retry}
          retrying={retrying}
          retryError={retryError}
        />
        <ModelCard queue={data.queue} />
      </div>
    </div>
  );
}
