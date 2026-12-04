import { Badge } from "../../../components/ui/Badge";
import { Callout } from "../../../components/ui/Callout";
import { cn } from "../../../utils/cn";
import { Card } from "../candidate/Card";
import { BandMarker } from "./BandMarker";
import { BandTable } from "./BandTable";
import { num, pValue, pct, type AttributeEntry, type GroupRow } from "./fairnessFormat";
import { ScrollArea } from "../../../components/ui/ScrollArea";

const TH = "px-ds-sm py-[10px] text-left text-label-s font-medium text-ink-muted";
const TD = "px-ds-sm py-ds-sm align-middle text-body-s text-ink-secondary";
const NUM = "text-right tabular-nums";

function Row({ row, label }: { row: GroupRow; label: string }) {
  if (row.suppressed) {
    return (
      <tr data-suppressed className="border-b border-line-subtle last:border-b-0">
        <th scope="row" className={`${TD} font-medium text-ink`}>
          {label}
        </th>
        <td colSpan={7} className={`${TD} text-ink-muted`}>
          Insufficient sample (fewer than 10 people): not shown and not compared
        </td>
      </tr>
    );
  }
  return (
    <tr data-flagged={row.outside_band || undefined} className={cn("border-b border-line-subtle last:border-b-0", row.outside_band && "bg-tint-warning-bg")}>
      <th scope="row" className={`${TD} font-medium text-ink`}>
        <span className="flex flex-wrap items-center gap-1">
          {label}
          {row.outside_band && <Badge tone="warning">Flag</Badge>}
          {row.highest && <span className="font-normal text-ink-muted">(highest rate)</span>}
        </span>
      </th>
      <td className={`${TD} ${NUM}`}>{row.considered}</td>
      <td className={`${TD} ${NUM}`}>{row.selected}</td>
      <td className={`${TD} ${NUM}`}>{pct(row.rate)}</td>
      <td className={TD}>
        <BandMarker ratio={row.impact_ratio} outside={row.outside_band} />
      </td>
      <td className={`${TD} ${NUM}`}>
        {pValue(row.p_value)}
        {row.significant && (
          <Badge tone="info" className="ml-1">
            p &lt; 0.05
          </Badge>
        )}
      </td>
      <td className={`${TD} ${NUM}`}>
        {num(row.mean_fit, 1)} <span className="text-ink-muted">(n={row.fit_count})</span>
      </td>
      <td className={`${TD} ${NUM}`}>
        {num(row.mean_interview_level)} <span className="text-ink-muted">(n={row.interview_count})</span>
      </td>
    </tr>
  );
}

/** One attribute at one step: each group's rate, its impact ratio against the highest rate, the
 *  p-value and the mean fit, then the check within fit bands. */
export function AttributeTable({ entry, labels }: { entry: AttributeEntry; labels: Record<string, string> }) {
  const prefer = entry.prefer_not;
  return (
    <Card
      title={entry.label}
      subtitle={
        entry.source === "cv"
          ? "Read from the parsed CV, not asked: every parsed applicant is counted. A gap here is a prompt to look at how the CV was judged."
          : undefined
      }
      aside={entry.flags.length > 0 ? <Badge tone="warning">{`${entry.flags.length} flag${entry.flags.length > 1 ? "s" : ""}`}</Badge> : undefined}
    >
      {entry.status !== "ok" && (
        <Callout tone="fairness" title="Small sample">
          Not enough data to compare: fewer than two groups have 10 or more people.
        </Callout>
      )}
      <ScrollArea label={`${entry.label} rates, scrolls sideways`} className="rounded-lg border border-line-subtle">
        <table className="w-full min-w-[820px] border-collapse text-left">
          <caption className="sr-only">{entry.label}: selection rate by group</caption>
          <thead>
            <tr className="border-b border-line-subtle bg-overlay">
              <th scope="col" className={TH}>Group</th>
              <th scope="col" className={`${TH} ${NUM}`}>Considered</th>
              <th scope="col" className={`${TH} ${NUM}`}>Selected</th>
              <th scope="col" className={`${TH} ${NUM}`}>Rate</th>
              <th scope="col" className={TH}>Impact ratio</th>
              <th scope="col" className={`${TH} ${NUM}`}>p-value</th>
              <th scope="col" className={`${TH} ${NUM}`}>Mean fit</th>
              <th scope="col" className={`${TH} ${NUM}`}>Mean interview level</th>
            </tr>
          </thead>
          <tbody>
            {entry.groups.map((row) => (
              <Row key={row.group} row={row} label={labels[row.group] ?? row.group} />
            ))}
          </tbody>
        </table>
      </ScrollArea>
      <p className="m-0 text-label-s text-ink-muted">
        Prefer not to say: {prefer.suppressed ? "fewer than 10" : prefer.count} (counted, never compared).
      </p>
      {entry.bands && <BandTable check={entry.bands} labels={labels} groups={entry.groups.map((g) => g.group)} />}
    </Card>
  );
}
