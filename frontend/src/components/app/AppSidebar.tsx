import { cn } from "../../utils/cn";
import { Logo } from "../ui/Logo";
import { NavGroup, NavItem } from "./NavItem";
import { navFor, type NavCounts } from "./nav";
import { UserCard } from "./UserCard";

type Props = {
  user: { name: string; role: string };
  /** Numbers the server already provides, by nav item id. Items without one show no count. */
  counts?: NavCounts;
  onSignOut: () => void;
  /** Icons only, 72px wide, with the labels as tooltips. */
  collapsed?: boolean;
  className?: string;
};

/** The workspace sidebar (Figma "App sidebar"): logo, the sections the role may open, and the
 *  signed-in user. */
export function AppSidebar({ user, counts, onSignOut, collapsed = false, className }: Props) {
  const sections = navFor(user.role, counts);
  return (
    <aside
      className={cn(
        "ds glass-panel flex h-full shrink-0 flex-col [scrollbar-color:var(--color-border-strong)_transparent] [scrollbar-width:thin] gap-[calc(var(--spacing-xs)/2)] overflow-y-auto px-ds-md py-ds-sm",
        collapsed ? "w-[72px] items-center px-[10px]" : "w-[248px]",
        className
      )}
    >
      <Logo size="sm" markOnly={collapsed} />
      {!collapsed && <p className="text-label-s text-ink-muted">Recruiter workspace</p>}
      <nav aria-label="Workspace" className="mt-[calc(var(--spacing-xs)/2)] flex w-full flex-col gap-[calc(var(--spacing-xs)/2)]">
        <NavGroup>
          {sections.map((section) => (
            <div key={section.title} role="group" aria-label={section.title} className="flex flex-col gap-[calc(var(--spacing-xs)/2)]">
              {collapsed ? (
                <span aria-hidden="true" className="mx-2 mt-[calc(var(--spacing-xs)/2)] h-px bg-line-subtle" />
              ) : (
                <p aria-hidden="true" className="pb-0 pl-[10px] pt-[calc(var(--spacing-xs)/2)] font-mono text-overline text-ink-subtle">
                  {section.title}
                </p>
              )}
              {section.items.map((item) => (
                <NavItem
                  key={item.id}
                  to={item.to}
                  label={item.label}
                  icon={item.icon}
                  count={item.count}
                  end={item.end}
                  active={item.active}
                  collapsed={collapsed}
                />
              ))}
            </div>
          ))}
        </NavGroup>
      </nav>
      <UserCard
        name={user.name}
        role={user.role}
        onSignOut={onSignOut}
        collapsed={collapsed}
        className="mt-auto w-full"
      />
    </aside>
  );
}
