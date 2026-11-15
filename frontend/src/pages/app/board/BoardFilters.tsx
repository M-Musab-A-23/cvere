import { Button } from "../../../components/ui/Button";
import { Segmented } from "../../../components/ui/Segmented";
import { Select } from "../../../components/ui/Select";
import { FLAG_LABELS, NO_FILTERS, TIERS, filtersActive, type Filters } from "./helpers";

type Props = { filters: Filters; onChange: (filters: Filters) => void };

const TIER_OPTIONS = [{ value: "", label: "All tiers" }, ...Object.entries(TIERS).map(([value, label]) => ({ value, label }))];
const FLAG_OPTIONS = [{ value: "", label: "Any flag" }, ...Object.entries(FLAG_LABELS).map(([value, label]) => ({ value, label }))];

/** The filters the board data supports: tier, flag and the system's suggestion. */
export function BoardFilters({ filters, onChange }: Props) {
  const set = (patch: Partial<Filters>) => onChange({ ...filters, ...patch });
  return (
    <div role="group" aria-label="Filter the board" className="flex flex-wrap items-center gap-ds-xs">
      <Select aria-label="Tier" options={TIER_OPTIONS} value={filters.tier} onChange={(e) => set({ tier: e.target.value })} className="w-[190px]" />
      <Select aria-label="Flag" options={FLAG_OPTIONS} value={filters.flag} onChange={(e) => set({ flag: e.target.value })} className="w-[190px]" />
      <Segmented
        aria-label="Suggestion"
        options={[
          { value: "all", label: "All" },
          { value: "suggested", label: "Suggested" },
        ]}
        value={filters.suggestedOnly ? "suggested" : "all"}
        onChange={(value) => set({ suggestedOnly: value === "suggested" })}
      />
      {filtersActive(filters) && (
        <Button variant="ghost" icon="x" onClick={() => onChange(NO_FILTERS)}>
          Clear filters
        </Button>
      )}
    </div>
  );
}
