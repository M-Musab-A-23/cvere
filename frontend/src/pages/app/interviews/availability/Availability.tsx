import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../../../api.js";
import { STAFF, useAuth } from "../../../../auth/AuthContext.jsx";
import { PageError } from "../../../../components/app/PageError";
import { Badge } from "../../../../components/ui/Badge";
import { Button } from "../../../../components/ui/Button";
import { Callout } from "../../../../components/ui/Callout";
import { Skeleton } from "../../../../components/ui/Skeleton";
import { useToast } from "../../../../components/ui/Toast";
import { DEFAULT_ZONE, formatRange } from "../../../../utils/time.js";
import useLoad from "../../../../utils/useLoad.js";
import { Card } from "../../candidate/Card";
import type { StageInfo } from "../shared/types";
import { SlotForm, type MyStage } from "./SlotForm";

type Slot = { id: number; starts_at: string; ends_at: string; job_title: string; stage: string; booking: { label: string } | null };

/** The stages this person sits on, across the jobs they can see. */
async function myStages(userId: number): Promise<MyStage[]> {
  const jobs = (await api.jobs()) as Array<{ id: number; title: string }>;
  const plans = (await Promise.all(jobs.map((j) => (api.interviewPlan(j.id) as Promise<{ stages: StageInfo[] }>).catch(() => null)))) as Array<{
    stages: StageInfo[];
  } | null>;
  return plans.flatMap((plan, i) =>
    (plan?.stages ?? []).filter((s) => s.interviewers.some((u) => u.id === userId)).map((s) => ({ ...s, job_title: jobs[i].title }))
  );
}

/** The interviewer's availability: publish new times and remove open ones. A booked slot stays,
 *  because a candidate holds it. */
export function Availability() {
  const { user } = useAuth();
  const userId = user?.id ?? 0;
  const staff = STAFF.includes(user?.role ?? "");
  const stages = useLoad<MyStage[]>(() => myStages(userId), [userId]);
  const slots = useLoad<{ slots: Slot[] }>(() => api.slots() as Promise<{ slots: Slot[] }>, []);
  const [error, setError] = useState<string | null>(null);
  const toast = useToast();
  const list = slots.data?.slots ?? [];

  async function remove(slot: Slot) {
    setError(null);
    try {
      await api.deleteSlot(slot.id);
      toast.show({ message: "Slot removed" });
      slots.reload();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <Card title="My availability" subtitle={`Candidates book these times themselves. Times are stored in UTC and shown here in ${DEFAULT_ZONE}.`}>
      {error && (
        <Callout tone="danger" title="That did not work" role="alert">
          {error}
        </Callout>
      )}
      {stages.loading && !stages.data ? (
        <Skeleton className="h-32 w-full" />
      ) : !stages.data ? (
        <PageError title="Your stages could not be loaded" message={stages.error?.message} onRetry={stages.retry} />
      ) : stages.data.length ? (
        <SlotForm
          stages={stages.data}
          existing={list}
          onPublished={(n) => {
            toast.show({ message: `${n} ${n === 1 ? "slot" : "slots"} published` });
            slots.reload();
          }}
        />
      ) : (
        <div className="flex flex-col gap-ds-xs">
          <p className="m-0 text-body-s text-ink-muted">You do not sit on any interview stage yet.</p>
          <p className="m-0 text-body-s text-ink-muted">
            {staff ? "Interviewers are chosen on each job's Interviews tab." : "Ask a recruiter to add you to a stage."}
          </p>
          {staff && (
            <Link to="/app/jobs" className="focus-ring w-fit rounded-sm text-label-m text-accent underline">
              Open the jobs
            </Link>
          )}
        </div>
      )}
      <h3 className="text-label-m text-ink">Upcoming slots</h3>
      {slots.loading && !slots.data ? (
        <Skeleton className="h-16 w-full" />
      ) : list.length ? (
        <ul className="m-0 flex list-none flex-col gap-ds-xs p-0" aria-label="Upcoming slots">
          {list.map((s) => (
            <li key={s.id} className="flex flex-wrap items-center justify-between gap-ds-sm border-b border-line-subtle pb-ds-xs text-body-s text-ink last:border-b-0">
              <span>
                {formatRange(s.starts_at, s.ends_at, DEFAULT_ZONE)} <span className="text-ink-muted">· {s.job_title}: {s.stage}</span>
              </span>
              {s.booking ? (
                <Badge tone="success">Booked: {s.booking.label}</Badge>
              ) : (
                <Button variant="ghost" onClick={() => remove(s)} aria-label={`Remove the slot ${formatRange(s.starts_at, s.ends_at, DEFAULT_ZONE)}`}>
                  Remove
                </Button>
              )}
            </li>
          ))}
        </ul>
      ) : (
        <p className="m-0 text-body-s text-ink-muted">No upcoming slots.</p>
      )}
    </Card>
  );
}
