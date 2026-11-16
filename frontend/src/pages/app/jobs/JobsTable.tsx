import { Link } from "react-router-dom";
import { Badge } from "../../../components/ui/Badge";
import { Table, TableBody, TableCell, TableHeadCell, TableHeader, TableRow } from "../../../components/ui/Table";
import { formatDate } from "../../../utils/format.js";
import { JOB_STATUS_LABELS, JOB_STATUS_TONES } from "./jobsFilter";
import type { Job } from "./types";

const LINK = "focus-ring rounded-sm text-accent underline-offset-2 hover:underline";

type Props = { jobs: readonly Job[]; staff: boolean };

/** The jobs in a table: status, applicants, dates, and links to the job and its board. */
export function JobsTable({ jobs, staff }: Props) {
  return (
    <Table caption="Jobs">
      <TableHeader>
        <TableHeadCell>Title</TableHeadCell>
        <TableHeadCell>Status</TableHeadCell>
        <TableHeadCell className="text-right">Applicants</TableHeadCell>
        <TableHeadCell>Created</TableHeadCell>
        <TableHeadCell>Published</TableHeadCell>
        {staff && (
          <TableHeadCell>
            <span className="sr-only">Board</span>
          </TableHeadCell>
        )}
      </TableHeader>
      <TableBody>
        {jobs.map((job) => (
          <TableRow key={job.id} className="hover:bg-overlay">
            <TableCell>
              <Link to={`/app/jobs/${job.id}`} className={`${LINK} text-label-m text-ink`}>
                {job.title}
              </Link>
              {job.department && <span className="block text-label-s text-ink-muted">{job.department}</span>}
            </TableCell>
            <TableCell>
              <Badge tone={JOB_STATUS_TONES[job.status]}>{JOB_STATUS_LABELS[job.status] ?? job.status}</Badge>
            </TableCell>
            <TableCell className="text-right tabular-nums">{job.application_count}</TableCell>
            <TableCell>{formatDate(job.created_at)}</TableCell>
            <TableCell>{job.published_at ? formatDate(job.published_at) : <span className="text-ink-muted">Not yet</span>}</TableCell>
            {staff && (
              <TableCell>
                <Link to={`/app/jobs/${job.id}/board`} className={LINK} aria-label={`Pipeline board for ${job.title}`}>
                  Board
                </Link>
              </TableCell>
            )}
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}
