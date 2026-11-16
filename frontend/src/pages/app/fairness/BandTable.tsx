import { Badge } from "../../../components/ui/Badge";
import { cn } from "../../../utils/cn";
import { VERDICTS, pct, type BandCheck, type GroupRow } from "./fairnessFormat";
import { ScrollArea } from "../../../components/ui/ScrollArea";

const TH = "px-ds-sm py-[10px] text-left text-label-s font-medium text-ink-muted";
const TD = "px-ds-sm py-ds-sm align-middle text-body-s text-ink-secondary";

function Cell({ row }: { row: GroupRow | undefined }) {
  if (!row || row.suppressed)
    return (
      <td data-suppressed className={`${TD} text-ink-muted`}>
        Insufficient sample
      </td>
    );
  return (
    <td data-flagged={row.outside_band || undefined} className={cn(TD, "tabular-nums", row.outside_band && "bg-tint-warning-bg")}>
      {pct(row.rate)}{" "}
      <span className="text-ink-muted">
        ({row.selected} of {row.considered})
      </span>
      {row.impact_ratio !== null && <> · ratio {row.impact_ratio.toFixed(2)}</>}
      {row.outside_band && (
        <Badge tone="warning" className="ml-1">
          Flag
        </Badge>
      )}
    </td>
  );
}

/** The same step within fit bands, to tell a gap the CV evidence explains from one between
 *  candidates of similar fit. */
export function BandTable({ check, labels, groups }: { check: BandCheck; labels: Record<string, string>; groups: string[] }) {
  return (
    <section aria-label="Within fit bands" className="flex flex-col gap-ds-xs">
      <h3 className="text-label-m text-ink">Within fit bands</h3>
      <p className="m-0 text-body-s font-medium text-ink" data-verdict={check.verdict}>
        {VERDICTS[check.verdict] ?? check.verdict}
      </p>
      <ScrollArea label="Rates within fit bands, scrolls sideways" className="rounded-lg border border-line-subtle">
        <table className="w-full min-w-[560px] border-collapse text-left">
          <caption className="sr-only">Selection rate by group within each fit band</caption>
          <thead>
            <tr className="border-b border-line-subtle bg-overlay">
              <th scope="col" className={TH}>Group</th>
              {check.bands.map((b) => (
                <th scope="col" key={b.band} className={TH}>
                  Fit {b.band}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {groups.map((group) => (
              <tr key={group} className="border-b border-line-subtle last:border-b-0">
                <th scope="row" className={`${TD} font-medium text-ink`}>
                  {labels[group] ?? group}
                </th>
                {check.bands.map((b) => (
                  <Cell key={b.band} row={b.groups.find((g) => g.group === group)} />
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </ScrollArea>
      {check.without_fit > 0 && <p className="m-0 text-label-s text-ink-muted">{check.without_fit} considered without a CV fit are not in any band.</p>}
    </section>
  );
}
