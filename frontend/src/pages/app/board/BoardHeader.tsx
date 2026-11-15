import { Link } from "react-router-dom";
import { Badge, type BadgeTone } from "../../../components/ui/Badge";
import { ButtonLink } from "../../../components/ui/Button";
import { Icon } from "../../../components/ui/Icon";
import { BoardFilters } from "./BoardFilters";
import { BoardSearch } from "./BoardSearch";
import { JobSwitcher } from "./JobSwitcher";
import type { Filters } from "./helpers";

type Props = {
  jobId: number;
  title: string;
  status: string;
  filters: Filters;
  onFilters: (filters: Filters) => void;
};

const STATUS: Record<string, { label: string; tone: BadgeTone }> = {
  open: { label: "Open", tone: "info" },
  closed: { label: "Closed", tone: "neutral" },
  draft: { label: "Draft", tone: "neutral" },
};

/** The top of the board (Figma "Pipeline board"): the breadcrumb, the job title and switcher, the
 *  links to the job's other pages, then the search and the filters. */
export function BoardHeader({ jobId, title, status, filters, onFilters }: Props) {
  const badge = STATUS[status] ?? { label: status, tone: "neutral" as const };
  return (
    <header className="flex flex-col gap-ds-sm">
      <div className="flex flex-wrap items-end justify-between gap-ds-sm">
        <div className="flex min-w-0 flex-col gap-1">
          <nav aria-label="Breadcrumb">
            <ol className="m-0 flex list-none items-center gap-2 p-0 text-label-m text-ink-muted">
              <li>
                <Link to="/app/jobs" className="focus-ring rounded-sm text-ink-muted no-underline hover:text-ink">
                  Jobs
                </Link>
              </li>
              <li aria-hidden="true" className="flex">
                <Icon name="chevron-right" size={16} />
              </li>
              <li aria-current="page" className="min-w-0 truncate text-ink-secondary">
                {title}
              </li>
            </ol>
          </nav>
          <div className="flex flex-wrap items-center gap-ds-xs">
            <h1 className="min-w-0 break-words text-h2 text-ink">{title}</h1>
            <Badge tone={badge.tone}>{badge.label}</Badge>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-ds-xs">
          <JobSwitcher jobId={jobId} title={title} />
          <ButtonLink to={`/app/jobs/${jobId}`} variant="secondary">
            Job and rubric
          </ButtonLink>
          <ButtonLink to={`/app/jobs/${jobId}?tab=ranking`} variant="secondary">
            Ranking
          </ButtonLink>
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-ds-xs">
        <BoardSearch value={filters.search} onChange={(search) => onFilters({ ...filters, search })} />
        <BoardFilters filters={filters} onChange={onFilters} />
        <p className="text-label-s text-ink-muted lg:ml-auto">Drag a card, or press M to move with the keyboard</p>
      </div>
    </header>
  );
}
