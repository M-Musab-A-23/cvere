import { useState } from "react";
import { InterviewersPanel } from "./InterviewersPanel";
import { StagePlan } from "./StagePlan";

/** The job's Interviews tab: the stages and who interviews. Assigning an interviewer reloads the
 *  plan, so the new person can be put on a stage at once. */
export function JobInterviewsTab({ jobId }: { jobId: number }) {
  const [version, setVersion] = useState(0);
  return (
    <div className="flex min-w-0 flex-col gap-ds-md">
      <StagePlan jobId={jobId} version={version} />
      <InterviewersPanel jobId={jobId} onChange={() => setVersion((v) => v + 1)} />
    </div>
  );
}
