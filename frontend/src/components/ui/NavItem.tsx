import { motion } from "motion/react";
import { createContext, useContext, useId } from "react";
import { NavLink } from "react-router-dom";
import { cn } from "../../utils/cn";
import { Icon, type IconName } from "./Icon";
import { usePillTransition } from "./usePillTransition";

const GroupId = createContext<string | null>(null);

/** Wrap a set of NavItems so the active pill slides between them instead of jumping. */
export function NavGroup({ children }: { children: React.ReactNode }) {
  const id = useId();
  return <GroupId.Provider value={id}>{children}</GroupId.Provider>;
}

type Props = {
  to: string;
  label: string;
  icon: IconName;
  /** A small count shown at the right, for example the number waiting for review. */
  count?: number;
  /** Force the active look (for the component gallery). Normally the route decides. */
  active?: boolean;
  /** Match only this exact path, not its children. */
  end?: boolean;
  className?: string;
};

/** A sidebar link. Active is sky with dark text (AA contrast); hover is a soft overlay. */
export function NavItem({ to, label, icon, count, active, end, className }: Props) {
  const group = useContext(GroupId);
  const own = useId();
  const transition = usePillTransition();
  return (
    <NavLink
      to={to}
      end={end}
      className={({ isActive }) =>
        cn(
          "focus-ring relative flex h-9 items-center gap-[10px] rounded-[10px] px-[10px] py-2 no-underline",
          "transition-colors duration-fast ease-out",
          (active ?? isActive) ? "text-ink-on-accent" : "text-ink-secondary hover:bg-overlay",
          className
        )
      }
    >
      {({ isActive }) => {
        const on = active ?? isActive;
        return (
          <>
            {on && (
              <motion.span
                layoutId={`${group ?? own}-nav-pill`}
                transition={transition}
                aria-hidden="true"
                className="absolute inset-0 rounded-[10px] bg-nav-active"
              />
            )}
            <Icon name={icon} size={16} className="relative shrink-0" />
            <span className="relative min-w-0 flex-1 truncate text-label-m">{label}</span>
            {count !== undefined && (
              <span
                className={cn(
                  "relative rounded-full px-[7px] py-px text-label-s",
                  on ? "bg-[#0b132424] text-ink-on-accent" : "bg-overlay text-ink-muted"
                )}
              >
                {count}
              </span>
            )}
          </>
        );
      }}
    </NavLink>
  );
}
