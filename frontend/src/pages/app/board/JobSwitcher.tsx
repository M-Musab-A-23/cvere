import { useMemo } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../../../api.js";
import { Select } from "../../../components/ui/Select";
import useLoad from "../../../utils/useLoad.js";
import { openJobs } from "./jobs";
import type { JobSummary } from "./types";

type Props = {
  jobId: number;
  /** The title of the job on screen, shown even if the job is no longer open. */
  title: string;
};

/** Lists the open jobs and opens the board of the one chosen. The job on screen is always in the
 *  list, so the select never shows a blank. */
export function JobSwitcher({ jobId, title }: Props) {
  const navigate = useNavigate();
  const { data } = useLoad<JobSummary[]>(() => api.jobs() as Promise<JobSummary[]>, []);
  const options = useMemo(() => {
    const list = openJobs(data ?? []).map((j) => ({ value: String(j.id), label: j.title }));
    return list.some((o) => o.value === String(jobId)) ? list : [{ value: String(jobId), label: title }, ...list];
  }, [data, jobId, title]);
  return (
    <Select
      aria-label="Job"
      options={options}
      value={String(jobId)}
      onChange={(e) => navigate(`/app/jobs/${e.target.value}/board`)}
      className="w-full sm:w-[260px]"
    />
  );
}
