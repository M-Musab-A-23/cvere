import { useId, useState } from "react";
import { Icon } from "../../../components/ui/Icon";
import { cn } from "../../../utils/cn";
import { DimensionDetail } from "./DimensionDetail";
import { LevelPips } from "./LevelPips";
import type { Dimension } from "./types";
import { formatWeight } from "../../../utils/weights";

/** "Weight 22% · cites EXP-0, PROJ-1": the weight and the claims the level rests on. */
export function dimensionMeta(dimension: Dimension): string {
  const cited = dimension.evidence.map((e) => e.claim_id).filter((id): id is string => Boolean(id));
  const parts = [`Weight ${formatWeight(dimension.weight)}`];
  parts.push(cited.length > 0 ? `cites ${cited.map((id) => id.toUpperCase()).join(", ")}` : "no cited claims");
  if (dimension.must_have) parts.push("must have");
  return parts.join(" · ");
}

/** One rubric dimension (Figma "Dimension score"): its name, weight and cited claims, and the
 *  level. A click or Enter on the row opens the reasoning and the evidence behind the level. */
export function DimensionRow({ dimension, defaultOpen = false }: { dimension: Dimension; defaultOpen?: boolean }) {
  const [open, setOpen] = useState(defaultOpen);
  const panel = useId();
  return (
    <li className="border-b border-line-subtle last:border-b-0">
      <div className="relative flex items-center justify-between gap-ds-md py-[14px]">
        <button
          type="button"
          aria-expanded={open}
          aria-controls={panel}
          onClick={() => setOpen((o) => !o)}
          className="focus-ring flex min-w-0 flex-1 items-start gap-2 rounded-sm text-left after:absolute after:inset-0 after:content-[''] max-sm:min-h-10"
        >
          <Icon name={open ? "chevron-down" : "chevron-right"} size={16} className="mt-[2px] shrink-0 text-ink-muted" />
          <span className="flex min-w-0 flex-col gap-[2px]">
            <span className="text-label-m text-ink">{dimension.name}</span>
            <span className="text-label-s text-ink-muted">{dimensionMeta(dimension)}</span>
          </span>
        </button>
        <LevelPips level={dimension.level} className={cn("pointer-events-none relative")} />
      </div>
      <div id={panel} hidden={!open} className="pb-ds-sm pl-6">
        {open && <DimensionDetail dimension={dimension} />}
      </div>
    </li>
  );
}
