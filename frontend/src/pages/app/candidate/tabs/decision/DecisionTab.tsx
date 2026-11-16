import { useCallback, useState } from "react";
import { api } from "../../../../../api.js";
import { Button } from "../../../../../components/ui/Button";
import { Callout } from "../../../../../components/ui/Callout";
import { Skeleton } from "../../../../../components/ui/Skeleton";
import { useToast } from "../../../../../components/ui/Toast";
import useLoad from "../../../../../utils/useLoad.js";
import { Card } from "../../Card";
import { DecisionForm } from "./DecisionForm";
import { DecisionHistory } from "./DecisionHistory";
import type { DecisionValues } from "./DecisionReasonModal";
import { DecisionSummary } from "./DecisionSummary";
import { FeedbackPanel } from "./FeedbackPanel";
import { OfferPanel } from "./OfferPanel";
import { PacketView } from "./PacketView";
import type { OfferStatus, Outcome, Packet } from "./types";

const DONE: Record<Outcome, string> = {
  offer: "The offer was proposed. An admin other than you approves it.",
  reject: "The candidate was rejected",
  hold: "The candidate was put on hold",
};

const OFFER_STAGES = ["offered", "hired", "offer_declined"];

/** Takes the server's own message when it sends one. */
function serverMessage(out: unknown, fallback: string): string {
  const text = (out as { message?: unknown } | null)?.message;
  return typeof text === "string" && text ? text : fallback;
}

type Props = { applicationId: string; onChange?: () => void };

/** The decision tab: the summary, the packet, the decision form, and what follows a decision
 *  (the offer, the hold, the feedback). Every step is a person's; nothing moves on its own. */
export function DecisionTab({ applicationId, onChange }: Props) {
  const { data: packet, error, loading, reload, retry } = useLoad<Packet>(
    () => api.decisionPacket(applicationId) as Promise<Packet>,
    [applicationId]
  );
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [offerStatus, setOfferStatus] = useState<OfferStatus | null>(null);
  const toast = useToast();
  const onOfferStatus = useCallback((s: OfferStatus | null) => setOfferStatus(s), []);

  if (loading && !packet) return <Skeleton className="h-64 w-full" />;
  if (!packet) {
    if (error?.status === 409) {
      return (
        <Callout tone="info" title="No decision packet yet">
          The decision packet is available once the interviews are done.
        </Callout>
      );
    }
    return (
      <Callout tone="danger" title="The decision could not be loaded" role="alert">
        <p className="m-0">{error?.message}</p>
        <Button className="mt-ds-xs" variant="secondary" icon="refresh" onClick={retry}>
          Try again
        </Button>
      </Callout>
    );
  }

  const changed = () => {
    reload();
    onChange?.();
  };
  async function decide(values: DecisionValues) {
    const out = await api.makeDecision(applicationId, values);
    toast.show({ message: serverMessage(out, DONE[values.outcome]) });
    changed();
  }
  async function release() {
    setBusy(true);
    setProblem(null);
    try {
      const out = await api.releaseHold(applicationId);
      toast.show({ message: serverMessage(out, "The hold was released") });
      changed();
    } catch (err) {
      setProblem((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const stage = packet.stage;
  return (
    <div className="flex min-w-0 flex-col gap-ds-md" aria-label="Decision">
      <DecisionSummary packet={packet} offerStatus={offerStatus} />
      {stage === "decision_pending" && (
        <Callout tone="info" title="Waiting for a second admin">
          The offer is waiting for approval by an admin other than {packet.decision?.proposed_by}.
        </Callout>
      )}
      {packet.can_decide && <DecisionForm packet={packet} onDecide={decide} />}
      {stage === "on_hold" && (
        <Card title="On hold">
          <p className="m-0 text-body-s text-ink-secondary">This candidate is on hold.</p>
          {problem && (
            <Callout tone="danger" title="The hold was not released" role="alert">
              {problem}
            </Callout>
          )}
          <div>
            <Button variant="secondary" loading={busy} onClick={release}>
              Release the hold
            </Button>
          </div>
        </Card>
      )}
      {OFFER_STAGES.includes(stage) && <OfferPanel applicationId={applicationId} onChange={changed} onStatus={onOfferStatus} />}
      {stage === "rejected" && packet.history.some((d) => d.outcome === "reject") && <FeedbackPanel applicationId={applicationId} />}
      <DecisionHistory history={packet.history} />
      <PacketView packet={packet} applicationId={applicationId} />
    </div>
  );
}
