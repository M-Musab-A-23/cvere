import { Badge } from "../../../../../components/ui/Badge";
import { Icon } from "../../../../../components/ui/Icon";
import { cn } from "../../../../../utils/cn";
import { exactTime, relativeTime } from "../../../../../utils/relativeTime";
import { isIdentityReveal, timelineIcon } from "./timelineIcons";

export type TimelineEntry = { id: number; at: string; actor: string; action: string; text: string };

const NO_PERSON = ["system", "candidate"];

/** The person to name under an event: none for the system or the candidate, and none when the
 *  description already names them ("Shortlisted by Sara Khan"), so they appear once. */
export function actorLine(entry: Pick<TimelineEntry, "actor" | "text">): string | null {
  if (NO_PERSON.includes(entry.actor)) return null;
  if (entry.text.toLocaleLowerCase().includes(entry.actor.toLocaleLowerCase())) return null;
  return entry.actor;
}

/** A vertical timeline: an icon per event on a line, then what happened, who did it and when (the
 *  exact time on hover). Identity reveals are marked so they are never missed. */
export function Timeline({ entries }: { entries: readonly TimelineEntry[] }) {
  return (
    <ol aria-label="Timeline" className="m-0 flex list-none flex-col p-0">
      {entries.map((entry, i) => {
        const reveal = isIdentityReveal(entry.action);
        const last = i === entries.length - 1;
        const actor = actorLine(entry);
        return (
          <li key={entry.id} data-action={entry.action} className="relative flex gap-ds-sm pb-ds-md last:pb-0">
            {!last && <span aria-hidden="true" className="absolute bottom-0 left-[17px] top-9 w-px bg-line-subtle" />}
            <span
              className={cn(
                "relative flex h-9 w-9 shrink-0 items-center justify-center rounded-full border",
                reveal ? "border-tint-warning-border bg-tint-warning-bg text-status-warning" : "border-line-subtle bg-overlay text-ink-secondary"
              )}
            >
              <Icon name={timelineIcon(entry.action)} size={16} />
            </span>
            <div className="flex min-w-0 flex-1 flex-col gap-1 pt-[6px]">
              <p className="m-0 flex flex-wrap items-center gap-2 text-body-s text-ink">
                <span className="min-w-0 break-words">{entry.text}</span>
                {reveal && <Badge tone="warning">Identity revealed</Badge>}
              </p>
              <p className="m-0 text-label-s text-ink-muted">
                {actor && <span>{actor} · </span>}
                <time dateTime={entry.at} title={exactTime(entry.at)}>
                  {relativeTime(entry.at)}
                </time>
              </p>
            </div>
          </li>
        );
      })}
    </ol>
  );
}
