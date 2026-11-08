import { useState } from "react";
import { Badge, Button, Callout, SectionCard, SkeletonLines, buttonClasses } from "../../components/ui";
import { api } from "../../api.js";
import type { Slot, StatusInterview } from "../../types/api";
import { cn } from "../../utils/cn";
import { browserZone, byDay, formatClock, formatRange, zoneLabel } from "../../utils/time.js";
import useLoad from "../../utils/useLoad.js";

type SlotsResponse = { slots: Slot[]; horizon_days: number };
type ApiProblem = Error & { status?: number };

type PickerProps = {
  token: string;
  interview: StatusInterview;
  zone: string;
  actionLabel: string;
  onChoose: (slotId: number) => Promise<void>;
  onCancel?: () => void;
};

// Open slots of the invited stage, by day, in the candidate's own time zone. `onChoose` books
// (or moves to) the chosen slot; a slot someone else just took gives a 409, and the list reloads.
export function SlotPicker({ token, interview, zone, actionLabel, onChoose, onCancel }: PickerProps) {
  const { data, error, loading, reload } = useLoad<SlotsResponse>(
    () => api.candidateSlots(token, interview.invitation_id),
    [token, interview.invitation_id]
  );
  const [chosen, setChosen] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  async function confirm() {
    if (chosen === null) return;
    setBusy(true);
    setProblem(null);
    try {
      await onChoose(chosen);
    } catch (err) {
      const e = err as ApiProblem;
      setProblem(e.message);
      if (e.status === 409) {
        setChosen(null);
        reload();
      }
    } finally {
      setBusy(false);
    }
  }

  if (loading && !data) return <SkeletonLines lines={3} />;
  if (error && !data)
    return (
      <Callout tone="danger" title="We could not load the times" role="alert">
        {error.message}
      </Callout>
    );
  const groups: { day: string; slots: Slot[] }[] = byDay(data!.slots, zone);
  return (
    <div className="flex flex-col gap-4">
      <p className="text-body-s text-ink-muted">
        Times are shown in your time zone, <strong className="text-ink">{zoneLabel(zone)}</strong>. Each interview takes{" "}
        {interview.duration_minutes} minutes.
      </p>
      {problem && (
        <Callout tone="danger" title="That did not work" role="alert">
          {problem}
        </Callout>
      )}
      {groups.length === 0 ? (
        <p className="text-body-s text-ink">There are no open times in the next {data!.horizon_days} days. Please check again later.</p>
      ) : (
        <fieldset className="m-0 flex min-w-0 flex-col gap-4 border-0 p-0">
          <legend className="mb-2 text-label-m text-ink">Choose a time</legend>
          {groups.map((group) => (
            <div key={group.day} className="flex flex-col gap-2">
              <h4 className="text-label-s text-ink-muted">{group.day}</h4>
              <div className="flex flex-wrap gap-3">
                {group.slots.map((slot) => (
                  <label key={slot.id} className="relative cursor-pointer">
                    <input
                      type="radio"
                      className="peer absolute inset-0 m-0 h-full w-full cursor-pointer opacity-0"
                      name={`slot-${interview.invitation_id}`}
                      value={slot.id}
                      checked={chosen === slot.id}
                      onChange={() => setChosen(slot.id)}
                    />
                    <span
                      className={cn(
                        "block rounded-[12px] border border-line-strong px-4 py-3 text-label-m text-ink transition-colors duration-fast ease-out hover:bg-overlay",
                        "peer-checked:border-2 peer-checked:border-accent peer-checked:bg-tint-accent-bg",
                        "peer-focus-visible:outline peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-[var(--color-focus-ring)]"
                      )}
                    >
                      {formatClock(slot.starts_at, zone)}–{formatClock(slot.ends_at, zone)}
                    </span>
                  </label>
                ))}
              </div>
            </div>
          ))}
        </fieldset>
      )}
      <div className="flex flex-wrap items-center gap-3">
        <Button disabled={chosen === null} loading={busy} onClick={confirm}>
          {actionLabel}
        </Button>
        {onCancel && (
          <Button variant="secondary" onClick={onCancel}>
            Keep my current time
          </Button>
        )}
        {!onCancel && <p className="text-label-s text-ink-muted">You can reschedule once, up to 12 hours before.</p>}
      </div>
    </div>
  );
}

type BookedProps = { token: string; interview: StatusInterview; zone: string; onChanged: (message: string) => void };

function Booked({ token, interview, zone, onChanged }: BookedProps) {
  const booking = interview.booking!;
  const [mode, setMode] = useState<"reschedule" | "cancel" | null>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  async function cancel() {
    setBusy(true);
    setProblem(null);
    try {
      await api.candidateCancel(token, booking.id);
      onChanged("Your interview is cancelled.");
    } catch (err) {
      setProblem((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <p className="text-body-m text-ink">
        Your interview: <strong>{formatRange(booking.starts_at, booking.ends_at, zone)}</strong>
      </p>
      <div className="flex flex-wrap gap-3">
        <a className={buttonClasses("secondary", "M")} href={api.candidateIcsUrl(token, booking.id)} download>
          Add to calendar (.ics)
        </a>
        {booking.can_change && interview.reschedules_left > 0 && mode === null && (
          <Button variant="secondary" onClick={() => setMode("reschedule")}>
            Reschedule
          </Button>
        )}
        {booking.can_change && mode === null && (
          <Button variant="danger" onClick={() => setMode("cancel")}>
            Cancel interview
          </Button>
        )}
      </div>
      {!booking.can_change && (
        <p className="text-label-s text-ink-muted">Changes are possible up to 12 hours before the interview. Please contact the recruiter.</p>
      )}
      {booking.can_change && interview.reschedules_left === 0 && (
        <p className="text-label-s text-ink-muted">You have already rescheduled once; you can still cancel up to 12 hours before.</p>
      )}
      {problem && (
        <Callout tone="danger" title="That did not work" role="alert">
          {problem}
        </Callout>
      )}
      {mode === "cancel" && (
        <div role="group" aria-label="Cancel the interview" className="flex flex-col gap-3 rounded-lg border border-line-subtle p-4">
          <p className="text-body-s text-ink">Cancel this interview? You can book a new time afterwards if times are open.</p>
          <div className="flex flex-wrap gap-3">
            <Button variant="danger" loading={busy} onClick={cancel}>
              Yes, cancel it
            </Button>
            <Button variant="secondary" onClick={() => setMode(null)}>
              No, keep it
            </Button>
          </div>
        </div>
      )}
      {mode === "reschedule" && (
        <SlotPicker
          token={token}
          interview={interview}
          zone={zone}
          actionLabel="Move my interview here"
          onCancel={() => setMode(null)}
          onChoose={async (slotId) => {
            await api.candidateReschedule(token, booking.id, slotId);
            onChanged("Your interview has been moved. You can reschedule only once.");
          }}
        />
      )}
    </div>
  );
}

type Props = { token: string; interviews: StatusInterview[] | undefined; onChanged?: () => void; zone?: string };

export default function BookInterview({ token, interviews, onChanged, zone = browserZone() }: Props) {
  const [notice, setNotice] = useState<string | null>(null);
  if (!interviews?.length) return null;
  const changed = (text: string) => {
    setNotice(text);
    onChanged?.();
  };
  const waiting = interviews.some((i) => !i.booking);
  return (
    <SectionCard
      tone="light"
      title={waiting ? "Book your interview" : "Your interview"}
      aside={<Badge tone={waiting ? "accent" : "success"}>{waiting ? "Invited" : "Booked"}</Badge>}
    >
      {notice && (
        <Callout tone="success" title={notice} role="status" />
      )}
      {interviews.map((interview) => (
        <div key={interview.invitation_id} className="flex flex-col gap-4">
          <h3 className="text-label-m text-ink">
            {interview.stage} <span className="text-ink-muted">· {interview.duration_minutes} minutes</span>
          </h3>
          {interview.booking ? (
            <Booked token={token} interview={interview} zone={zone} onChanged={changed} />
          ) : (
            <SlotPicker
              token={token}
              interview={interview}
              zone={zone}
              actionLabel="Book this time"
              onChoose={async (slotId) => {
                await api.book(token, interview.invitation_id, slotId);
                changed("Your interview is booked. You can add it to your calendar below.");
              }}
            />
          )}
        </div>
      ))}
    </SectionCard>
  );
}
