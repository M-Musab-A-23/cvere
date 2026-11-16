import { Icon } from "../../../components/ui/Icon";
import { cn } from "../../../utils/cn";
import type { MoveChipState } from "./chip";

/** The chip under the code on the dragged card: where the card would go if it were dropped now. */
export function MoveChip({ chip }: { chip: MoveChipState }) {
  return (
    <p
      data-testid="move-chip"
      data-kind={chip.kind}
      className={cn(
        "m-0 flex w-fit max-w-full items-center gap-1 rounded-full border px-2 py-px text-label-s",
        chip.kind === "allowed"
          ? "border-tint-accent-border bg-tint-accent-bg text-ink"
          : "border-tint-neutral-border bg-tint-neutral-bg text-ink-secondary"
      )}
    >
      {chip.kind === "none" && "Drag to a lane"}
      {chip.kind === "blocked" && `Can't move to ${chip.to}`}
      {chip.kind === "allowed" && (
        <>
          <span>{chip.from}</span>
          <Icon name="arrow-right" size={16} className="shrink-0" />
          <span>{chip.to}</span>
        </>
      )}
    </p>
  );
}
