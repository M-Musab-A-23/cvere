import { useEffect, useState } from "react";
import { api } from "../../../../../api.js";
import { Badge } from "../../../../../components/ui/Badge";
import { Button } from "../../../../../components/ui/Button";
import { Callout } from "../../../../../components/ui/Callout";
import { Skeleton } from "../../../../../components/ui/Skeleton";
import { useToast } from "../../../../../components/ui/Toast";
import { formatDate, formatDateTime } from "../../../../../utils/format.js";
import useLoad from "../../../../../utils/useLoad.js";
import { Card } from "../../Card";
import { OFFER_STATUS, OFFER_TONES } from "./helpers";
import { OfferMessage } from "./OfferMessage";
import { OfferSendForm } from "./OfferSendForm";
import type { OfferData, OfferStatus, SentMessage } from "./types";
import { WithdrawOffer } from "./WithdrawOffer";

type Props = {
  applicationId: string;
  onChange?: () => void;
  /** Tells the tab where the offer stands, for the next step in the summary. */
  onStatus?: (status: OfferStatus | null) => void;
};

/** The offer of an approved offer decision: write it, preview the letter, send it, follow it up. */
export function OfferPanel({ applicationId, onChange, onStatus }: Props) {
  const { data, error, loading, reload, retry } = useLoad<OfferData>(() => api.offer(applicationId) as Promise<OfferData>, [applicationId]);
  const [sent, setSent] = useState<SentMessage | null>(null);
  const [message, setMessage] = useState<SentMessage | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const toast = useToast();

  const status = data ? (data.offer?.status ?? null) : undefined;
  useEffect(() => {
    if (status !== undefined) onStatus?.(status);
  }, [status, onStatus]);

  if (loading && !data) return <Skeleton className="h-40 w-full" />;
  if (!data) {
    return (
      <Callout tone="danger" title="The offer could not be loaded" role="alert">
        <p className="m-0">{error?.message}</p>
        <Button className="mt-ds-xs" variant="secondary" icon="refresh" onClick={retry}>
          Try again
        </Button>
      </Callout>
    );
  }
  const offer = data.offer;
  const done = (text: string) => {
    toast.show({ message: text });
    reload();
    onChange?.();
  };

  async function newMessage() {
    if (!offer) return;
    setProblem(null);
    try {
      setMessage((await api.offerMessage(offer.id)) as SentMessage);
    } catch (err) {
      setProblem((err as Error).message);
    }
  }

  return (
    <Card title="Offer" aside={offer ? <Badge tone={OFFER_TONES[offer.status]}>{OFFER_STATUS[offer.status]}</Badge> : undefined}>
      {data.can_send && !sent && (
        <OfferSendForm
          applicationId={applicationId}
          defaults={data.defaults}
          onSent={(result) => {
            setSent(result);
            done("The offer was sent");
          }}
        />
      )}
      {sent && <OfferMessage message={sent.message} link={sent.link} />}
      {offer && (
        <div className="flex flex-col gap-ds-sm">
          <p className="m-0 text-body-s text-ink">
            {offer.job_title}, starting {formatDate(offer.start_date)}. Reply by {formatDateTime(offer.response_deadline)}.
          </p>
          {offer.status === "declined" && <p className="m-0 text-body-s text-ink-muted">Reason given: {offer.decline_reason ?? "none"}.</p>}
          {offer.status === "accepted" && <p className="m-0 text-body-s text-ink-muted">The candidate accepted the offer.</p>}
          {offer.status === "withdrawn" && (
            <p className="m-0 text-body-s text-ink-muted">
              Withdrawn by {offer.withdrawn_by}: {offer.withdraw_reason}
            </p>
          )}
          {offer.status === "expired" && <p className="m-0 text-body-s text-ink-muted">The deadline passed without an answer.</p>}
          <p className="m-0">
            <a
              href={api.offerLetterUrl(offer.id)}
              target="_blank"
              rel="noreferrer"
              className="focus-ring rounded-sm text-body-s text-accent underline"
            >
              Open the letter (PDF)
            </a>
          </p>
          {offer.status === "sent" && !sent && (
            <div className="flex flex-wrap gap-ds-xs">
              <Button variant="secondary" icon="copy" onClick={newMessage}>
                Copy the message again
              </Button>
              <WithdrawOffer offer={offer} onDone={() => done("The offer was withdrawn")} />
            </div>
          )}
          {problem && (
            <Callout tone="danger" title="That did not work" role="alert">
              {problem}
            </Callout>
          )}
          {message && <OfferMessage message={message.message} link={message.link} />}
        </div>
      )}
      {!offer && !data.can_send && <p className="m-0 text-body-s text-ink-muted">There is no offer to send.</p>}
    </Card>
  );
}
