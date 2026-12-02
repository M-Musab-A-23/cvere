import { attentionFlagCount, type ParseFlag } from "../../utils/parseFlags";
import { Icon } from "../ui/Icon";

/** A small warning sign beside a candidate when reading the CV raised a HIGH or MEDIUM security
 *  flag; nothing otherwise. The count is in its accessible name. It never hides or rejects anyone. */
export function CvSecurityMarker({ flags }: { flags?: readonly Pick<ParseFlag, "severity">[] | null }) {
  const count = attentionFlagCount(flags);
  if (count === 0) return null;
  const high = (flags ?? []).some((f) => f.severity === "HIGH");
  const label = `CV security flags: ${count}`;
  return (
    <span title={label} className="inline-flex shrink-0">
      <Icon name="alert-triangle" aria-label={label} className={high ? "text-status-danger" : "text-status-warning"} />
    </span>
  );
}
