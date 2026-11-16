import { Badge } from "../../../components/ui/Badge";
import { Callout } from "../../../components/ui/Callout";
import type { Flag } from "./types";

/** The flags the assessment raised, for a person to look at. They never reject a candidate. */
export function FlagList({ flags }: { flags: readonly Flag[] }) {
  if (flags.length === 0) return null;
  return (
    <Callout tone="warning" title={`${flags.length} ${flags.length === 1 ? "flag" : "flags"} for review`}>
      <ul className="m-0 flex list-none flex-col gap-1 p-0">
        {flags.map((flag, i) => (
          <li key={`${flag.type}-${i}`} className="flex flex-wrap items-center gap-2">
            {flag.type === "ownership_check" && (
              <Badge tone="warning" noDot>
                Check with candidate
              </Badge>
            )}
            <span>{flag.detail}</span>
          </li>
        ))}
      </ul>
      <p className="m-0 mt-2 text-label-s text-ink-muted">Flags are signals for you to look at. They never reject a candidate.</p>
    </Callout>
  );
}
