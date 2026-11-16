import { useState } from "react";
import { api } from "../../../../../api.js";
import { Button } from "../../../../../components/ui/Button";
import { Callout } from "../../../../../components/ui/Callout";
import { Select } from "../../../../../components/ui/Select";
import { Textarea } from "../../../../../components/ui/Textarea";
import { useToast } from "../../../../../components/ui/Toast";
import { DEFAULT_ZONE, formatRange } from "../../../../../utils/time.js";
import useLoad from "../../../../../utils/useLoad.js";
import type { Booking, OpenSlot } from "../../../interviews/shared/types";
import { MIN_REASON } from "./stageStatus";

type Props = { booking: Booking; onDone: () => void };

/** Move or cancel a booked interview. Both need a reason, which goes in the audit log. */
export function ChangeBooking({ booking, onDone }: Props) {
  const [mode, setMode] = useState<"reschedule" | "cancel" | null>(null);
  const [reason, setReason] = useState("");
  const [slot, setSlot] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const toast = useToast();
  const { data: slots } = useLoad<{ slots: OpenSlot[] } | null>(
    () => (mode === "reschedule" ? (api.slots({ stage_id: booking.stage_id }) as Promise<{ slots: OpenSlot[] }>) : Promise.resolve(null)),
    [mode, booking.stage_id]
  );
  const open = (slots?.slots ?? []).filter((s) => !s.booking);
  const reasonOk = reason.trim().length >= MIN_REASON;

  async function run() {
    setBusy(true);
    setError(null);
    try {
      if (mode === "cancel") await api.cancelBooking(booking.id, reason.trim());
      else await api.rescheduleBooking(booking.id, Number(slot), reason.trim());
      toast.show({ message: mode === "cancel" ? "The interview was cancelled" : "The interview was moved" });
      setMode(null);
      setReason("");
      setSlot("");
      onDone();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  if (!mode) {
    return (
      <div className="flex flex-wrap gap-ds-xs">
        <Button variant="secondary" onClick={() => setMode("reschedule")}>
          Reschedule
        </Button>
        <Button variant="danger" onClick={() => setMode("cancel")}>
          Cancel interview
        </Button>
      </div>
    );
  }
  return (
    <div
      className="flex flex-col gap-ds-sm rounded-lg border border-line-subtle p-ds-md"
      role="group"
      aria-label={mode === "cancel" ? "Cancel the interview" : "Reschedule the interview"}
    >
      {mode === "reschedule" && (
        <Select
          label="New time"
          value={slot}
          onChange={(e) => setSlot(e.target.value)}
          options={[
            { value: "", label: "Choose an open slot" },
            ...open.map((s) => ({ value: String(s.id), label: `${formatRange(s.starts_at, s.ends_at, DEFAULT_ZONE)} · ${s.interviewer}` })),
          ]}
        />
      )}
      <Textarea
        label="Reason"
        rows={2}
        value={reason}
        onChange={(e) => setReason(e.target.value)}
        helper={`At least ${MIN_REASON} characters. Recorded in the audit log.`}
      />
      {error && (
        <Callout tone="danger" title="That did not work" role="alert">
          {error}
        </Callout>
      )}
      <div className="flex flex-wrap gap-ds-xs">
        <Button
          variant={mode === "cancel" ? "danger" : "primary"}
          loading={busy}
          disabled={!reasonOk || (mode === "reschedule" && !slot)}
          onClick={run}
        >
          {mode === "cancel" ? "Cancel the interview" : "Move the interview"}
        </Button>
        <Button variant="ghost" onClick={() => setMode(null)} disabled={busy}>
          Back
        </Button>
      </div>
    </div>
  );
}
