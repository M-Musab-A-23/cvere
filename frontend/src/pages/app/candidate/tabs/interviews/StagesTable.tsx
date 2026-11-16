import { Badge } from "../../../../../components/ui/Badge";
import { Table, TableBody, TableCell, TableHeadCell, TableHeader, TableRow } from "../../../../../components/ui/Table";
import { DEFAULT_ZONE, formatRange } from "../../../../../utils/time.js";
import type { Booking, StageEntry } from "../../../interviews/shared/types";
import { stageStatus } from "./stageStatus";

type Props = { entries: readonly StageEntry[]; bookings: Record<number, Booking | undefined> };

/** The stages of the interview plan for this candidate: who interviews, when, and where it stands. */
export function StagesTable({ entries, bookings }: Props) {
  return (
    <Table caption="Interview stages for this candidate">
      <TableHeader>
        <TableHeadCell>Stage</TableHeadCell>
        <TableHeadCell>Interviewer</TableHeadCell>
        <TableHeadCell>Date and time</TableHeadCell>
        <TableHeadCell>Status</TableHeadCell>
      </TableHeader>
      <TableBody>
        {entries.map(({ stage, invitation }) => {
          const booking = bookings[stage.id];
          const status = stageStatus(invitation, booking);
          return (
            <TableRow key={stage.id}>
              <TableCell>
                {stage.position}. {stage.name} <span className="text-ink-muted">· {stage.duration_minutes} min</span>
              </TableCell>
              <TableCell>{stage.interviewers.map((u) => u.full_name).join(", ") || "None assigned"}</TableCell>
              <TableCell>{booking ? formatRange(booking.starts_at, booking.ends_at, DEFAULT_ZONE) : "Not scheduled"}</TableCell>
              <TableCell>
                <Badge tone={status.tone}>{status.label}</Badge>
              </TableCell>
            </TableRow>
          );
        })}
      </TableBody>
    </Table>
  );
}
