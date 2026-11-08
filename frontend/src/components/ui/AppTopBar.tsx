import { cn } from "../../utils/cn";
import { Avatar } from "./Avatar";
import { Icon, type IconName } from "./Icon";
import { Search } from "./Search";

type Props = {
  search: { value: string; onChange: (value: string) => void; placeholder?: string };
  /** The local model's state, for example "Model idle · 0 queued". */
  queue: { label: string; state: "idle" | "busy" | "error" };
  user: { name: string; role: string };
  onHelp?: () => void;
  onMessages?: () => void;
  className?: string;
};

const dot = { idle: "bg-status-success", busy: "bg-accent", error: "bg-status-danger" } as const;

function RoundButton({ icon, label, onClick }: { icon: IconName; label: string; onClick: () => void }) {
  return (
    <button
      type="button"
      aria-label={label}
      onClick={onClick}
      className="focus-ring hidden h-[38px] w-[38px] shrink-0 items-center sm:flex justify-center rounded-full bg-overlay text-ink-secondary hover:text-ink"
    >
      <Icon name={icon} size={16} />
    </button>
  );
}

/** The workspace top bar: search, the model queue indicator, quick actions and the user. */
export function AppTopBar({ search, queue, user, onHelp, onMessages, className }: Props) {
  return (
    <header className={cn("glass-panel flex h-[60px] items-center gap-ds-sm !rounded-card px-[14px] py-[10px]", className)}>
      <Search
        aria-label="Search candidates, jobs and claims"
        shortcut="⌘K"
        placeholder={search.placeholder ?? "Search candidates, jobs, claims…"}
        value={search.value}
        onChange={(e) => search.onChange(e.target.value)}
        className="min-w-0 flex-1 md:w-[420px] md:flex-none"
      />
      <div className="hidden min-w-0 flex-1 md:block" />
      <span
        role="status"
        className="hidden shrink-0 items-center gap-2 rounded-full bg-overlay px-3 py-[7px] text-label-s text-ink-secondary md:inline-flex"
      >
        <span aria-hidden="true" className={cn("h-2 w-2 rounded-full", dot[queue.state])} />
        <Icon name="cpu" size={14} />
        {queue.label}
      </span>
      {onHelp && <RoundButton icon="info" label="Help" onClick={onHelp} />}
      {onMessages && <RoundButton icon="mail" label="Messages" onClick={onMessages} />}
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
