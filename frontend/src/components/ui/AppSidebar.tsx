import { cn } from "../../utils/cn";
import { Avatar } from "./Avatar";
import { Icon, type IconName } from "./Icon";
import { Logo } from "./Logo";
import { NavGroup, NavItem } from "./NavItem";

export type SidebarSection = {
  title: string;
  items: Array<{ to: string; label: string; icon: IconName; count?: number; end?: boolean }>;
};

type Props = {
  sections: SidebarSection[];
  user: { name: string; role: string };
  onLogout: () => void;
  /** The small line under the logo. */
  subtitle?: string;
  className?: string;
};

/** The recruiter workspace sidebar: a glass panel with grouped navigation and the signed-in user. */
export function AppSidebar({ sections, user, onLogout, subtitle = "Recruiter workspace", className }: Props) {
  return (
    <aside
      className={cn(
        "glass-panel flex h-full w-[248px] shrink-0 flex-col gap-[6px] overflow-y-auto px-ds-md py-[18px]",
        className
      )}
    >
      <Logo size="sm" />
      <p className="text-label-s text-ink-muted">{subtitle}</p>
      <nav aria-label="Workspace" className="mt-3 flex flex-col gap-[6px]">
        <NavGroup>
          {sections.map((section) => (
            <div key={section.title} className="flex flex-col gap-[6px]">
              <p className="pb-1 pl-[10px] pt-3 font-mono text-overline text-ink-subtle">{section.title}</p>
              {section.items.map((item) => (
                <NavItem key={item.to} {...item} />
              ))}
            </div>
          ))}
        </NavGroup>
      </nav>
      <div className="mt-auto flex items-center gap-[10px] rounded-[14px] bg-overlay p-[10px]">
        <Avatar name={user.name} size={32} />
        <div className="flex min-w-0 flex-1 flex-col">
          <span className="truncate text-label-m text-ink">{user.name}</span>
          <span className="truncate text-label-s capitalize text-ink-muted">{user.role}</span>
        </div>
        <button
          type="button"
          onClick={onLogout}
          aria-label="Log out"
          className="focus-ring rounded-sm p-1 text-ink-secondary hover:text-ink"
        >
          <Icon name="log-out" size={16} />
        </button>
      </div>
    </aside>
  );
}
