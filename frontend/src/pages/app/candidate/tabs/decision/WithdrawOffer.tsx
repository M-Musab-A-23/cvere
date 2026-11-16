import { useState } from "react";
import { api } from "../../../../../api.js";
import { Button } from "../../../../../components/ui/Button";
import { Callout } from "../../../../../components/ui/Callout";
import { Modal } from "../../../../../components/ui/Modal";
import { Textarea } from "../../../../../components/ui/Textarea";
import { MIN_WITHDRAW } from "./helpers";
import type { Offer } from "./types";

type Props = { offer: Offer; onDone: () => void };

/** Withdraw a sent offer. It is destructive, so it asks in a dialog and needs a reason. */
export function WithdrawOffer({ offer, onDone }: Props) {
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit() {
    setBusy(true);
    setError(null);
    try {
      await api.withdrawOffer(offer.id, reason.trim());
      setOpen(false);
      setReason("");
      onDone();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const close = () => {
    if (busy) return;
    setOpen(false);
    setError(null);
  };

  return (
    <>
      <Button variant="danger" onClick={() => setOpen(true)}>
        Withdraw the offer
      </Button>
      <Modal open={open} title="Withdraw the offer" onClose={close}>
        <Textarea
          data-autofocus
          label="Reason for withdrawing"
          rows={3}
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          helper={`At least ${MIN_WITHDRAW} characters. The candidate is not shown the reason.`}
        />
        {error && (
          <Callout tone="danger" title="The offer was not withdrawn" role="alert">
            {error}
          </Callout>
        )}
        <div className="flex flex-wrap justify-end gap-ds-xs">
          <Button variant="ghost" onClick={close} disabled={busy}>
            Cancel
          </Button>
          <Button variant="danger" loading={busy} disabled={reason.trim().length < MIN_WITHDRAW} onClick={submit}>
            Withdraw
          </Button>
        </div>
      </Modal>
    </>
  );
}
