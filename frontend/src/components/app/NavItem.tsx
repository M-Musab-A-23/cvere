import { motion } from "motion/react";
import { createContext, useContext, useId, type ReactNode } from "react";
import { Link, NavLink, useLocation } from "react-router-dom";
import { cn } from "../../utils/cn";
import { Icon, type IconName } from "../ui/Icon";
import { usePillTransition } from "../ui/usePillTransition";

const PillId = createContext<string | null>(null);

/** Wrap the items of one sidebar so the active pill slides between them (one shared layoutId). */
export function NavGroup({ children }: { children: ReactNode }) {
  const id = useId();
  return <PillId.Provider value={id}>{children}</PillId.Provider>;
}

type Props = {
  to: string;
  label: string;
  icon: IconName;
  /** A number the server already provides, for example the open jobs. Left out when unknown. */
  count?: number;
  /** Match only this exact path, not the pages below it. */
  end?: boolean;
  /** Icon only, with the label as a tooltip. */
  collapsed?: boolean;
  /** Decides from the path whether the item is current, instead of matching `to`. For a page that
   *  lives under another item's path, such as the board under /app/jobs. */
  active?: (pathname: string) => boolean;
  className?: string;
};

/** A sidebar link (Figma "Nav item"). Active is the sky pill with dark text, hover is a soft
 *  overlay. The pill slides to the next item with the shared spring and does not move for people
 *  who ask for reduced motion. The router sets aria-current="page" on the active link. */
export function NavItem({ to, label, icon, count, end, collapsed = false, active, className }: Props) {
  const group = useContext(PillId);
  const own = useId();
  const transition = usePillTransition();
  const { pathname } = useLocation();
  const name = count === undefined ? label : `${label}, ${count}`;
  const classes = (isActive: boolean) =>
    cn(
      "focus-ring group relative flex h-9 items-center gap-[10px] rounded-[10px] px-[10px] py-2 no-underline [@media(max-height:1000px)]:h-8 [@media(max-height:1000px)]:py-1",
      "transition-colors duration-fast ease-out",
      collapsed && "justify-center px-0",
      isActive ? "text-ink-on-accent" : "text-ink-secondary hover:bg-overlay hover:text-ink",
      className
    );
  const content = (isActive: boolean) => (
    <>
      {isActive && (
        <motion.span
          layoutId={`${group ?? own}-nav-pill`}
          transition={transition}
          aria-hidden="true"
          className="absolute inset-0 rounded-[10px] bg-nav-active"
        />
      )}
      <Icon name={icon} size={16} className="relative shrink-0" />
      {!collapsed && <span className="relative min-w-0 flex-1 truncate text-label-m">{label}</span>}
      {!collapsed && count !== undefined && (
        <span
          className={cn(
            "relative rounded-full px-[7px] py-px text-label-s",
            isActive ? "bg-[#0b132424] text-ink-on-accent" : "bg-overlay text-ink-muted"
          )}
        >
          <span className="sr-only">, </span>
          {count}
        </span>
      )}
      {collapsed && (
        <span
          aria-hidden="true"
          className="pointer-events-none absolute left-full top-1/2 z-40 ml-2 hidden -translate-y-1/2 whitespace-nowrap rounded-[8px] border border-line-strong bg-canvas px-[10px] py-[6px] text-label-s text-ink group-hover:block group-focus-visible:block"
        >
          {name}
        </span>
      )}
    </>
  );
  if (active) {
    const isActive = active(pathname);
    return (
      <Link to={to} aria-label={collapsed ? name : undefined} aria-current={isActive ? "page" : undefined} className={classes(isActive)}>
        {content(isActive)}
      </Link>
    );
  }
  return (
    <NavLink to={to} end={end} aria-label={collapsed ? name : undefined} className={({ isActive }) => classes(isActive)}>
      {({ isActive }) => content(isActive)}
    </NavLink>
  );
}
