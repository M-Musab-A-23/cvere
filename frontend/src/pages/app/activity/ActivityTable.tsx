import { Link } from "react-router-dom";
import { Badge } from "../../../components/ui/Badge";
import { Icon } from "../../../components/ui/Icon";
import { cn } from "../../../utils/cn";
import { exactTime, relativeTime } from "../../../utils/relativeTime";
import { labelFor } from "../candidate/constants";
import { isIdentityReveal } from "../candidate/tabs/timeline/timelineIcons";
import type { ActivityRow } from "./activityFilters";
import { ScrollArea } from "../../../components/ui/ScrollArea";

const TH = "px-5 py-[10px] text-left text-label-s font-medium text-ink-muted";
const TD = "px-5 py-[14px] align-middle text-body-s text-ink-secondary";
const LINK = "focus-ring rounded-sm text-accent underline-offset-2 hover:underline";

function About({ row }: { row: ActivityRow }) {
  if (row.entity_type === "application" && row.entity_id) {
    return (
      <Link to={`/app/candidates/${row.entity_id}`} className={`${LINK} font-mono text-mono-s`}>
        {labelFor(row.entity_id)}
      </Link>
    );
  }
  if (row.job_id) {
    return (
      <Link to={`/app/jobs/${row.job_id}`} className={LINK}>
        {row.job_title || `Job ${row.job_id}`}
      </Link>
    );
  }
  return <span className="text-ink-muted">{row.entity_type}</span>;
}

/** The audit log, newest first. An identity reveal is marked so it is never missed. */
export function ActivityTable({ rows }: { rows: readonly ActivityRow[] }) {
  return (
    <div className="glass-card overflow-hidden p-0">
      <ScrollArea label="Activity log, scrolls sideways">
        <table className="w-full min-w-[720px] border-collapse text-left">
          <caption className="sr-only">Activity log</caption>
          <thead>
            <tr className="border-b border-line-subtle bg-overlay">
              <th scope="col" className={TH}>When</th>
              <th scope="col" className={TH}>Who</th>
              <th scope="col" className={TH}>What happened</th>
              <th scope="col" className={TH}>About</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => {
              const reveal = isIdentityReveal(row.action);
              return (
                <tr key={row.id} data-action={row.action} className={cn("border-b border-line-subtle last:border-b-0 hover:bg-overlay", reveal && "bg-tint-warning-bg")}>
                  <td className={`${TD} whitespace-nowrap`}>
                    <time dateTime={row.at} title={exactTime(row.at)}>
                      {relativeTime(row.at)}
                    </time>
                  </td>
                  <td className={TD}>{row.actor}</td>
                  <td className={`${TD} text-ink`}>
                    <span className="flex flex-wrap items-center gap-2">
                      {reveal && (
                        <Badge tone="warning">
                          <Icon name="eye" size={16} />
                          Identity revealed
                        </Badge>
                      )}
                      {row.text}
                    </span>
                  </td>
                  <td className={TD}>
                    <About row={row} />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </ScrollArea>
    </div>
  );
}
