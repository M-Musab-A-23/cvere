import { Fragment } from "react";
import { Link } from "react-router-dom";
import { Badge, type BadgeTone } from "../../../../components/ui/Badge";
import { Button } from "../../../../components/ui/Button";
import { cn } from "../../../../utils/cn";
import { TIER_TONES } from "../../board/CardBadges";
import { BandBar } from "../../candidate/BandBar";
import { Explanation } from "../../candidate/Explanation";
import type { RankItem } from "../../candidate/types";
import { stageLabel, stageTone } from "../../../../utils/stages";
import { TIERS, groupByTier, hasFlag, rankDisplay } from "./rankingHelpers";
import { ScrollArea } from "../../../../components/ui/ScrollArea";

const STABILITY_TONES: Record<string, BadgeTone> = { stable: "success", moderate: "neutral", sensitive: "warning" };
const STABILITY_LABELS: Record<string, string> = { stable: "Stable", moderate: "Moderate", sensitive: "Sensitive" };
const TH = "px-ds-sm py-[10px] text-left text-label-s font-medium text-ink-muted";
const TD = "px-ds-sm py-ds-sm align-middle text-body-s text-ink-secondary";
const COLUMNS = 10;

type Props = {
  /** Every ranked candidate, for the tie ranges and the rank above. */
  items: readonly RankItem[];
  /** The candidates the filters leave. */
  visible: readonly RankItem[];
  selected: ReadonlySet<number>;
  expanded: ReadonlySet<number>;
  onToggleSelect: (id: number) => void;
  onToggleExpand: (id: number) => void;
  /** The revealed names by application, when a person asked to see them. */
  names?: Record<number, string | null | undefined>;
};

/** The ranked candidates grouped by tier, each with its fit and plausible range, coverage,
 *  stability, flags and stage, and a "Why" row that explains the place. */
export function RankingTable({ items, visible, selected, expanded, onToggleSelect, onToggleExpand, names = {} }: Props) {
  return (
    <div className="glass-card overflow-hidden p-0">
      <ScrollArea label="Ranking, scrolls sideways">
        <table aria-describedby="ranking-help" aria-label="Ranking" className="w-full min-w-[960px] border-collapse text-left">
          <thead>
            <tr className="border-b border-line-subtle bg-overlay">
              <th scope="col" className={TH}>
                <span className="sr-only">Select</span>
              </th>
              <th scope="col" className={`${TH} text-right`}>Rank</th>
              <th scope="col" className={TH}>Candidate</th>
              <th scope="col" className={TH}>Tier</th>
              <th scope="col" className={TH} title="Fit on a 0 to 100 scale; the bar shows the plausible range given low-confidence and missing evidence">
                Fit and range
              </th>
              <th scope="col" className={`${TH} text-right`}>Coverage</th>
              <th scope="col" className={TH} title="How much the rank moves when every rubric weight changes by up to 15%">
                Stability
              </th>
              <th scope="col" className={TH}>Flags</th>
              <th scope="col" className={TH}>Stage</th>
              <th scope="col" className={TH}>
                <span className="sr-only">Details</span>
              </th>
            </tr>
          </thead>
          {groupByTier(visible).map((group) => (
            <tbody key={group.tier} aria-label={group.label} data-tier={group.tier}>
              <tr className="border-b border-line-subtle">
                <th scope="colgroup" colSpan={COLUMNS} className="bg-glass px-ds-sm py-2 text-left">
                  <span className="flex items-center gap-2 text-label-m text-ink">
                    <Badge tone={TIER_TONES[group.tier] ?? "neutral"}>{group.label}</Badge>
                    <span className="text-label-s text-ink-muted">{group.items.length}</span>
                  </span>
                </th>
              </tr>
              {group.items.map((item) => {
                const display = rankDisplay(item, items);
                const index = items.indexOf(item);
                const open = expanded.has(item.application_id);
                const above = index > 0 ? items[index - 1].rank : null;
                const name = names[item.application_id];
                return (
                  <Fragment key={item.application_id}>
                    <tr data-rank-row className={cn("border-b border-line-subtle transition-colors duration-fast hover:bg-overlay", display.tied && "bg-glass")}>
                      <td className={TD}>
                        <input
                          type="checkbox"
                          className="focus-ring h-4 w-4 accent-accent"
                          aria-label={`Select ${item.label}`}
                          checked={selected.has(item.application_id)}
                          onChange={() => onToggleSelect(item.application_id)}
                        />
                      </td>
                      <td className={`${TD} text-right tabular-nums`}>
                        {display.tied ? (
                          <>
                            <strong className="text-ink">tied</strong> <span className="whitespace-nowrap text-ink-muted">{display.text}</span>
                          </>
                        ) : (
                          <strong className="text-ink">{display.text}</strong>
                        )}
                      </td>
                      <td className={TD}>
                        <Link to={`/app/candidates/${item.application_id}`} className="focus-ring rounded-sm font-mono text-mono-s text-ink underline-offset-2 hover:underline">
                          {name ?? item.label}
                        </Link>
                        {name && <span className="block font-mono text-label-s text-ink-muted">{item.label}</span>}
                        {item.suggested && (
                          <Badge tone="accent" className="mt-1">
                            Suggested
                          </Badge>
                        )}
                      </td>
                      <td className={TD}>
                        <Badge tone={TIER_TONES[item.tier] ?? "neutral"}>{TIERS[item.tier] ?? item.tier}</Badge>
                      </td>
                      <td className={`${TD} min-w-[160px]`}>
                        <span className="flex items-center gap-ds-xs">
                          <strong className="w-8 text-right tabular-nums text-ink">{Math.round(item.fit_adjusted)}</strong>
                          <BandBar fit={item.fit_adjusted} band={item.band} className="w-24" />
                        </span>
                        <span className="block pl-10 text-label-s tabular-nums text-ink-muted">
                          {Math.round(item.band[0])}–{Math.round(item.band[1])}
                        </span>
                      </td>
                      <td className={`${TD} text-right tabular-nums`}>{Math.round(item.coverage * 100)}%</td>
                      <td className={TD}>
                        {item.stability && (
                          <span title={`Rank ${item.stability.min_rank} to ${item.stability.max_rank} when weights change`}>
                            <Badge tone={STABILITY_TONES[item.stability.label] ?? "neutral"}>{STABILITY_LABELS[item.stability.label] ?? "Unknown"}</Badge>
                          </span>
                        )}
                      </td>
                      <td className={TD}>
                        <span className="flex flex-wrap gap-1">
                          {hasFlag(item, "must_have_gap") && <Badge tone="warning">Must-have gap</Badge>}
                          {hasFlag(item, "contradicted_claim") && <Badge tone="danger">Contradicted</Badge>}
                          {hasFlag(item, "ownership_check") && <Badge tone="warning">Check with candidate</Badge>}
                        </span>
                      </td>
                      <td className={TD}>{item.stage && <Badge tone={stageTone(item.stage)}>{stageLabel(item.stage)}</Badge>}</td>
                      <td className={TD}>
                        <Button
                          variant="ghost"
                          aria-expanded={open}
                          aria-label={open ? `Hide explanation for ${item.label}` : `Why ${item.label} is ranked here`}
                          onClick={() => onToggleExpand(item.application_id)}
                        >
                          {open ? "Hide" : "Why"}
                        </Button>
                      </td>
                    </tr>
                    {open && (
                      <tr data-explain-row className="border-b border-line-subtle">
                        <td colSpan={COLUMNS} className="px-ds-md py-ds-sm">
                          <Explanation item={item} rankAbove={above} />
                        </td>
                      </tr>
                    )}
                  </Fragment>
                );
              })}
            </tbody>
          ))}
        </table>
      </ScrollArea>
    </div>
  );
}
