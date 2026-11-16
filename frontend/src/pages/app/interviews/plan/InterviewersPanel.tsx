import { useState } from "react";
import { api } from "../../../../api.js";
import { PageError } from "../../../../components/app/PageError";
import { Button } from "../../../../components/ui/Button";
import { Callout } from "../../../../components/ui/Callout";
import { Select } from "../../../../components/ui/Select";
import { Skeleton } from "../../../../components/ui/Skeleton";
import { useToast } from "../../../../components/ui/Toast";
import useLoad from "../../../../utils/useLoad.js";
import { Card } from "../../candidate/Card";
import type { Person } from "../shared/types";

type Interviewers = { assigned: Array<Person & { email: string }>; available: Person[] };

/** Who interviews for this job. Assigned interviewers see the job and its candidates in the
 *  interview stages, never their identities. */
export function InterviewersPanel({ jobId, onChange }: { jobId: number; onChange?: () => void }) {
  const { data, error, loading, reload, retry } = useLoad<Interviewers>(() => api.jobInterviewers(jobId) as Promise<Interviewers>, [jobId]);
  const [choice, setChoice] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const toast = useToast();

  async function run(name: string, fn: () => Promise<unknown>, done: string) {
    setBusy(name);
    setActionError(null);
    try {
      await fn();
      toast.show({ message: done });
      setChoice("");
      reload();
      onChange?.();
    } catch (err) {
      setActionError((err as Error).message);
    } finally {
      setBusy(null);
    }
  }

  return (
    <Card title="Interviewers" subtitle="Assigned interviewers see this job and its candidates in the interview stages, never their identities.">
      {loading && !data && <Skeleton className="h-24 w-full" />}
      {!loading && !data && <PageError title="The interviewers could not be loaded" message={error?.message} onRetry={retry} />}
      {actionError && (
        <Callout tone="danger" title="That did not work" role="alert">
          {actionError}
        </Callout>
      )}
      {data && (
        <>
          {data.assigned.length === 0 ? (
            <p className="m-0 text-body-s text-ink-muted">No interviewers assigned yet.</p>
          ) : (
            <ul className="m-0 flex list-none flex-col gap-ds-xs p-0">
              {data.assigned.map((u) => (
                <li key={u.id} className="flex flex-wrap items-center justify-between gap-ds-sm border-b border-line-subtle pb-ds-xs last:border-b-0">
                  <span className="text-body-s text-ink">
                    {u.full_name} <span className="text-ink-muted">{u.email}</span>
                  </span>
                  <Button
                    variant="ghost"
                    loading={busy === `remove-${u.id}`}
                    aria-label={`Remove ${u.full_name}`}
                    onClick={() => run(`remove-${u.id}`, () => api.removeInterviewer(jobId, u.id), `${u.full_name} was removed`)}
                  >
                    Remove
                  </Button>
                </li>
              ))}
            </ul>
          )}
          <div className="flex flex-wrap items-end gap-ds-xs">
            <Select
              label="Interviewer to assign"
              value={choice}
              onChange={(e) => setChoice(e.target.value)}
              options={[{ value: "", label: "Choose an interviewer" }, ...data.available.map((u) => ({ value: String(u.id), label: u.full_name }))]}
            />
            <Button
              variant="secondary"
              disabled={!choice}
              loading={busy === "assign"}
              onClick={() => run("assign", () => api.assignInterviewer(jobId, Number(choice)), "Interviewer assigned")}
            >
              Assign
            </Button>
          </div>
          {data.available.length === 0 && data.assigned.length === 0 && (
            <p className="m-0 text-body-s text-ink-muted">There are no active interviewer accounts. An admin can add them under Users.</p>
          )}
        </>
      )}
    </Card>
  );
}
