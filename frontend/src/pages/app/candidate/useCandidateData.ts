import { useCallback, useEffect, useState } from "react";
import { api } from "../../../api.js";
import { formatElapsed, parseServerDate } from "../../../utils/format.js";
import useLoad from "../../../utils/useLoad.js";
import type { BoardData } from "../board/types";
import { labelFor } from "./constants";
import type { Application, Assessment, Job, Ranking } from "./types";

const IN_PROGRESS = ["pending", "running"];
const POLL_MS = 3000;

/** Seconds since `startedAt`, ticking once a second while `active`. */
export function useElapsed(startedAt: string | null | undefined, active: boolean): number {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    if (!active) return undefined;
    const start = parseServerDate(startedAt)?.getTime() ?? Date.now();
    const tick = () => setSeconds(Math.max(0, Math.floor((Date.now() - start) / 1000)));
    tick();
    const timer = setInterval(tick, 1000);
    return () => clearInterval(timer);
  }, [startedAt, active]);
  return seconds;
}

export { formatElapsed };

/** Everything the candidate page loads: the application and its assessment for every role, and for
 *  staff the job, its board and its ranking. Parsing and assessment run in the background, so the
 *  application and the assessment are polled until they finish. */
export function useCandidateData(applicationId: string, staff: boolean) {
  const application = useLoad<Application>(() => api.application(applicationId) as Promise<Application>, [applicationId]);
  const assessment = useLoad<Assessment>(() => api.assessment(applicationId) as Promise<Assessment>, [applicationId]);
  const jobId = application.data?.job_id;
  // Bumped after a change, so the board and the ranking are read again.
  const [version, setVersion] = useState(0);
  const bump = useCallback(() => setVersion((v) => v + 1), []);
  const job = useLoad<Job | null>(() => (jobId ? (api.job(jobId) as Promise<Job>) : Promise.resolve(null)), [jobId]);
  const board = useLoad<BoardData | null>(
    () => (jobId && staff ? (api.board(jobId) as Promise<BoardData>) : Promise.resolve(null)),
    [jobId, staff, version]
  );
  const ranking = useLoad<Ranking | null>(
    () => (jobId && staff ? (api.ranking(jobId) as Promise<Ranking>) : Promise.resolve(null)),
    [jobId, staff, version]
  );

  const result = assessment.data;
  const status = result?.status;
  const running = status !== undefined && IN_PROGRESS.includes(status);
  const parsePending = application.data?.parse_status === "pending";

  const reloadApplication = application.reload;
  const reloadAssessment = assessment.reload;
  const reloadAll = useCallback(() => {
    reloadApplication();
    reloadAssessment();
  }, [reloadApplication, reloadAssessment]);

  useEffect(() => {
    if (!running && !parsePending) return undefined;
    const timer = setInterval(reloadAll, POLL_MS);
    return () => clearInterval(timer);
  }, [running, parsePending, reloadAll]);

  const elapsed = useElapsed(result?.started_at, running);

  const app = application.data;
  const card = board.data?.cards.find((c) => String(c.application_id) === String(applicationId));
  const rankItem = ranking.data?.candidates.find((c) => String(c.application_id) === String(applicationId));
  const stage = card?.stage ?? app?.stage;
  const moves = board.data?.moves ?? [];
  const available = moves.filter((m) => m.from === stage);

  return {
    application,
    assessment,
    job: job.data,
    board: board.data,
    ranking: ranking.data,
    app,
    result,
    status,
    running,
    parsePending,
    parsed: app?.parse_status === "parsed" || app?.parse_status === "partial",
    elapsed,
    card,
    rankItem,
    stage,
    moves,
    available,
    label: labelFor(applicationId),
    version,
    bump,
    reloadAll,
    reloadAssessment,
    reloadApplication,
  };
}
