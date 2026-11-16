import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../../../../api.js";
import { Badge } from "../../../../../components/ui/Badge";
import { Button } from "../../../../../components/ui/Button";
import { Callout } from "../../../../../components/ui/Callout";
import { useToast } from "../../../../../components/ui/Toast";
import { DEFAULT_ZONE, formatRange } from "../../../../../utils/time.js";
import { KitView } from "../../../interviews/shared/KitView";
import type { Booking, KitDimension, StageEntry } from "../../../interviews/shared/types";
import { ChangeBooking } from "./ChangeBooking";
import { InvitationMessage } from "./InvitationMessage";
import { stageStatus } from "./stageStatus";

type Props = {
  applicationId: string;
  entry: StageEntry;
  booking: Booking | undefined;
  /** Staff invite, reschedule and edit kits; an interviewer only reads. */
  staff: boolean;
  canInvite: boolean;
  onChange: () => void;
};

type Message = { message: string; link: string };

/** One interview stage for this candidate: the invitation, the booked time and an expandable
 *  interview kit. */
export function StageCard({ applicationId, entry, booking, staff, canInvite, onChange }: Props) {
  const { stage, invitation, kit } = entry;
  const [message, setMessage] = useState<Message | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const toast = useToast();
  const status = stageStatus(invitation, booking);

  async function run(name: string, fn: () => Promise<unknown>, done: string) {
    setBusy(name);
    setError(null);
    try {
      await fn();
      toast.show({ message: done });
      onChange();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(null);
    }
  }

  return (
    <section className="glass-card flex min-w-0 flex-col gap-ds-sm p-ds-lg" aria-labelledby={`stage-${stage.id}`}>
      <div className="flex flex-wrap items-start justify-between gap-ds-sm">
        <h3 id={`stage-${stage.id}`} className="text-h4 text-ink">
          {stage.position}. {stage.name} <span className="text-body-s text-ink-muted">· {stage.duration_minutes} min</span>
        </h3>
        <Badge tone={status.tone}>{status.label}</Badge>
      </div>
      {error && (
        <Callout tone="danger" title="That did not work" role="alert">
          {error}
        </Callout>
      )}
      {!invitation ? (
        staff && (
          <div className="flex flex-wrap items-center gap-ds-sm">
            <Button
              variant="secondary"
              disabled={!canInvite}
              title={canInvite ? undefined : "Only a shortlisted candidate can be invited"}
              loading={busy === "invite"}
              onClick={() =>
                run(
                  "invite",
                  async () => setMessage((await api.invite(applicationId, stage.id)) as Message),
                  "The candidate was invited to this stage"
                )
              }
            >
              Invite to this stage
            </Button>
            <span className="text-label-s text-ink-muted">Inviting prepares the interview kit and gives you a message to send.</span>
          </div>
        )
      ) : (
        <>
          <p className="m-0 text-body-s text-ink-muted">Invited by {invitation.invited_by}</p>
          {booking && (
            <div className="flex flex-col gap-ds-xs">
              <p className="m-0 text-body-s text-ink">
                Booked: <strong>{formatRange(booking.starts_at, booking.ends_at, DEFAULT_ZONE)}</strong>{" "}
                <Link to={`/app/interviews/${booking.id}`} className="focus-ring rounded-sm text-accent underline">
                  Open the interview page
                </Link>
              </p>
              {staff && <ChangeBooking booking={booking} onDone={onChange} />}
            </div>
          )}
          {staff && !message && (
            <div>
              <Button
                variant="secondary"
                loading={busy === "message"}
                onClick={() =>
                  run(
                    "message",
                    async () => setMessage((await api.invitationMessage(invitation.id)) as Message),
                    "Invitation message ready"
                  )
                }
              >
                Copy invitation message
              </Button>
            </div>
          )}
        </>
      )}
      {message && <InvitationMessage message={message.message} link={message.link} />}
      {kit && (
        <details className="rounded-lg border border-line-subtle">
          <summary className="focus-ring flex cursor-pointer items-center justify-between gap-ds-sm rounded-lg px-ds-md py-ds-sm text-label-m text-ink">
            <span>Interview kit</span>
            <span className="text-label-s text-ink-muted">Version {kit.version}</span>
          </summary>
          <div className="flex flex-col gap-ds-sm border-t border-line-subtle p-ds-md">
            {staff && kit.status !== "generating" && (
              <div>
                <Button
                  variant="secondary"
                  icon="refresh"
                  loading={busy === "regenerate"}
                  onClick={() => run("regenerate", () => api.regenerateKit(applicationId, stage.id), "The kit is being regenerated")}
                >
                  Regenerate
                </Button>
              </div>
            )}
            <KitView kit={kit} onSave={(dims: KitDimension[]) => api.saveKit(kit.id, dims).then(onChange)} />
          </div>
        </details>
      )}
    </section>
  );
}
