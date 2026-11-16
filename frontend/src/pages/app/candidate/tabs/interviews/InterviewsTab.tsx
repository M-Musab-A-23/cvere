import { useEffect } from "react";
import { api } from "../../../../../api.js";
import { Button, ButtonLink } from "../../../../../components/ui/Button";
import { Callout } from "../../../../../components/ui/Callout";
import { EmptyState } from "../../../../../components/ui/EmptyState";
import { Skeleton } from "../../../../../components/ui/Skeleton";
import useLoad from "../../../../../utils/useLoad.js";
import type { ApplicationInterviews, InterviewResultsData } from "../../../interviews/shared/types";
import { InterviewResults } from "./InterviewResults";
import { StageCard } from "./StageCard";
import { StagesTable } from "./StagesTable";
import { INVITABLE_STAGES } from "./stageStatus";

type Props = {
  applicationId: string;
  /** Staff see the results and can invite; an interviewer sees only the stages they sit on. */
  staff: boolean;
  /** The id of the job, for the "Add a stage" link. */
  jobId?: number;
};

const POLL_MS = 3000;

/** The Interviews tab of a candidate: the stages in a table, a card per stage with the invitation and
 *  the kit, and the interview results. */
export function InterviewsTab({ applicationId, staff, jobId }: Props) {
  const { data, error, loading, reload, retry } = useLoad<[ApplicationInterviews, InterviewResultsData | null]>(
    () =>
      Promise.all([
        api.applicationInterviews(applicationId) as Promise<ApplicationInterviews>,
        staff ? (api.interviewResults(applicationId) as Promise<InterviewResultsData>) : Promise.resolve(null),
      ]),
    [applicationId, staff]
  );
  const generating = data?.[0].stages.some((s) => s.kit?.status === "generating");
  useEffect(() => {
    if (!generating) return undefined;
    const timer = setInterval(reload, POLL_MS);
    return () => clearInterval(timer);
  }, [generating, reload]);

  if (loading && !data) return <Skeleton className="h-48 w-full" />;
  if (!data) {
    return (
      <Callout tone="danger" title="The interviews could not be loaded" role="alert">
        <p className="m-0">{error?.message}</p>
        <Button className="mt-ds-xs" variant="secondary" icon="refresh" onClick={retry}>
          Try again
        </Button>
      </Callout>
    );
  }
  const [interviews, results] = data;
  const bookings = Object.fromEntries((results?.bookings ?? []).map((b) => [b.stage_id, b]));
  if (interviews.stages.length === 0) {
    return (
      <EmptyState
        title={staff ? "No interview stage yet" : "No interview stage for you"}
        icon="calendar"
        action={
          staff && jobId != null ? (
            <ButtonLink to={`/app/jobs/${jobId}?tab=interviews`} variant="secondary">
              Add a stage
            </ButtonLink>
          ) : undefined
        }
      >
        {staff ? "Define the stages of the interview plan on the job, then invite the candidate." : "You sit on no interview stage for this candidate."}
      </EmptyState>
    );
  }
  return (
    <div className="flex min-w-0 flex-col gap-ds-md">
      <StagesTable entries={interviews.stages} bookings={bookings} />
      {staff && <InterviewResults results={results} />}
      {interviews.stages.map((entry) => (
        <StageCard
          key={entry.stage.id}
          applicationId={applicationId}
          entry={entry}
          booking={bookings[entry.stage.id]}
          staff={staff}
          canInvite={INVITABLE_STAGES.includes(interviews.stage)}
          onChange={reload}
        />
      ))}
    </div>
  );
}
