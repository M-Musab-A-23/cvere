import { useState } from "react";
import { api } from "../../../../../api.js";
import { Button } from "../../../../../components/ui/Button";
import { Callout } from "../../../../../components/ui/Callout";
import { Skeleton } from "../../../../../components/ui/Skeleton";
import { useToast } from "../../../../../components/ui/Toast";
import useLoad from "../../../../../utils/useLoad.js";
import { Card } from "../../Card";
import { FeedbackEditor } from "./FeedbackEditor";
import type { FeedbackData } from "./types";

/** Feedback for a candidate rejected after the interviews: prepare, edit, approve. Nothing reaches
 *  the candidate until a person approves it. */
export function FeedbackPanel({ applicationId }: { applicationId: string }) {
  const { data, error, loading, reload, retry } = useLoad<FeedbackData>(() => api.feedback(applicationId) as Promise<FeedbackData>, [applicationId]);
  const [busy, setBusy] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const toast = useToast();

  async function run(name: string, call: () => Promise<unknown>, done: string) {
    setBusy(name);
    setProblem(null);
    try {
      await call();
      toast.show({ message: done });
      reload();
    } catch (err) {
      setProblem((err as Error).message);
    } finally {
      setBusy(null);
    }
  }

  if (loading && !data) return <Skeleton className="h-40 w-full" />;
  if (!data) {
    return (
      <Callout tone="danger" title="The feedback could not be loaded" role="alert">
        <p className="m-0">{error?.message}</p>
        <Button className="mt-ds-xs" variant="secondary" icon="refresh" onClick={retry}>
          Try again
        </Button>
      </Callout>
    );
  }
  const feedback = data.feedback;
  const prepare = () => run("prepare", () => api.prepareFeedback(applicationId), "Feedback prepared from the packet");
  return (
    <Card title="Feedback for the candidate">
      {problem && (
        <Callout tone="danger" title="That did not work" role="alert">
          {problem}
        </Callout>
      )}
      {!feedback ? (
        <>
          <p className="m-0 text-body-s text-ink-muted">Nothing is shown to the candidate until you prepare, check and approve feedback.</p>
          <div>
            <Button loading={busy === "prepare"} disabled={!data.can_prepare} onClick={prepare}>
              Prepare feedback
            </Button>
          </div>
        </>
      ) : (
        <>
          <FeedbackEditor
            feedback={feedback}
            busy={busy}
            onSave={(s, d) => run("save", () => api.saveFeedback(applicationId, s, d), "Feedback saved")}
            onApprove={() => run("approve", () => api.approveFeedback(applicationId), "Feedback approved and shown to the candidate")}
          />
          <div>
            <Button variant="ghost" icon="refresh" loading={busy === "prepare"} onClick={prepare}>
              Start again from the packet
            </Button>
          </div>
        </>
      )}
    </Card>
  );
}
