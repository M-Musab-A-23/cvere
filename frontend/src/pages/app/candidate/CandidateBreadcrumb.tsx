import { Link } from "react-router-dom";
import { Icon } from "../../../components/ui/Icon";

type Props = {
  jobId: number | undefined;
  jobTitle: string | undefined;
  /** Staff open the job's board; an interviewer, who has no board, opens the job. */
  staff: boolean;
  /** 1-based place in the job's ranking, or null when the candidate is not ranked. Staff only. */
  position: number | null;
  total: number;
};

const LINK = "focus-ring rounded-sm text-ink-muted no-underline hover:text-ink";

/** "Job title > Ranking . 1 of 8" above the candidate's code (Figma "Candidate Assessment"). */
export function CandidateBreadcrumb({ jobId, jobTitle, staff, position, total }: Props) {
  const job = jobTitle ?? "Job";
  const jobHref = jobId ? `/app/jobs/${jobId}${staff ? "/board" : ""}` : "/app/jobs";
  return (
    <nav aria-label="Breadcrumb">
      <ol className="m-0 flex list-none flex-wrap items-center gap-2 p-0 text-label-m text-ink-muted">
        <li className="min-w-0">
          <Link to={jobHref} className={`${LINK} block max-w-[28ch] truncate`}>
            {job}
          </Link>
        </li>
        {staff && (
          <>
            <li aria-hidden="true" className="flex">
              <Icon name="chevron-right" size={16} />
            </li>
            <li aria-current="page" className="text-ink-secondary">
              {position === null ? "Not ranked" : `Ranking · ${position} of ${total}`}
            </li>
          </>
        )}
      </ol>
    </nav>
  );
}
