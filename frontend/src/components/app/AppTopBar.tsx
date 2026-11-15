import { cn } from "../../utils/cn";
import { Avatar } from "../ui/Avatar";
import { Icon } from "../ui/Icon";
import { Search } from "../ui/Search";
import type { ModelStatus } from "./useModelStatus";

type Props = {
  user: { name: string; role: string };
  /** The model state, or null when the server has not said (the pill is then left out). */
  model: ModelStatus | null;
  /** Shows the menu button that opens the drawer. */
  onOpenMenu?: () => void;
  menuOpen?: boolean;
  menuControls?: string;
  className?: string;
};

/** The workspace top bar (Figma "App top bar"): search, the model state and the user. Search
 *  has no endpoint yet, so it is disabled and says so. */
export function AppTopBar({ user, model, onOpenMenu, menuOpen = false, menuControls, className }: Props) {
  return (
    <header className={cn("ds glass-panel flex h-[60px] shrink-0 items-center gap-ds-sm !rounded-card px-[14px] py-[10px]", className)}>
      {onOpenMenu && (
        <button
          type="button"
          onClick={onOpenMenu}
          aria-label="Open menu"
          aria-expanded={menuOpen}
          aria-controls={menuControls}
          className="focus-ring flex h-[38px] w-[38px] shrink-0 items-center justify-center rounded-full bg-overlay text-ink-secondary hover:text-ink"
        >
          <Icon name="menu" size={18} />
        </button>
      )}
      <div title="Search arrives later" className="min-w-0 flex-1 md:w-[420px] md:flex-none">
        <Search aria-label="Search candidates, jobs and claims" placeholder="Search arrives later" disabled />
      </div>
      <div className="hidden min-w-0 flex-1 md:block" />
      {model && (
        <span
          role="status"
          className="hidden shrink-0 items-center gap-2 rounded-full bg-overlay px-3 py-[7px] text-label-s text-ink-secondary md:inline-flex"
        >
          <span aria-hidden="true" className={cn("h-2 w-2 rounded-full", model.busy ? "bg-accent" : "bg-status-success")} />
          <Icon name="cpu" size={16} />
          {model.label}
        </span>
      )}
      <div className="flex shrink-0 items-center gap-[10px]">
        <Avatar name={user.name} />
        <div className="hidden flex-col sm:flex">
          <span className="text-label-m text-ink">{user.name}</span>
          <span className="text-label-s capitalize text-ink-muted">{user.role}</span>
        </div>
      </div>
    </header>
  );
}
