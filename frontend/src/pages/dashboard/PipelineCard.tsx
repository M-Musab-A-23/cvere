import { cn } from "../../utils/cn";
import { TextLink } from "../../components/ui/Button";
import type { DashboardJob } from "../../types/api";
import { pipeline } from "./helpers";

const BAR: Record<string, string> = {
  applied: "bg-status-info",
  screened: "bg-accent",
  shortlisted: "bg-status-success",
  later: "bg-status-warning",
  rejected: "bg-ink-muted",
};

/** Candidates per stage across the open jobs. The bars are for the eye; the counts are the
 *  content. */
export function PipelineCard({ jobs }: { jobs: DashboardJob[] }) {
  const rows = pipeline(jobs);
  const max = Math.max(1, ...rows.map((r) => r.count));
  return (
    <section aria-labelledby="pipeline-heading" className="glass-card flex flex-col gap-ds-md p-5">
      <h2 id="pipeline-heading" className="text-h4 text-ink">
        Pipeline by stage
      </h2>
      <ul className="flex flex-col gap-3">
        {rows.map((row) => (
          <li key={row.key} className="flex items-center gap-3 text-label-s text-ink-secondary">
            <span className="w-[88px] shrink-0">{row.label}</span>
            <span aria-hidden="true" className="h-2 min-w-0 flex-1 rounded-full bg-overlay">
              <span className={cn("block h-2 rounded-full", BAR[row.key])} style={{ width: `${(row.count / max) * 100}%` }} />
            </span>
            <span className="w-8 shrink-0 text-right text-label-m text-ink">{row.count}</span>
          </li>
        ))}
      </ul>
      <TextLink to="/app/jobs" className="mt-auto self-start">
        See the jobs
      </TextLink>
    </section>
  );
}
