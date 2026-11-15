import { Link } from "react-router-dom";
import { cn } from "../../utils/cn";
import { Avatar } from "../ui/Avatar";
import { Icon } from "../ui/Icon";

type Props = {
  name: string;
  role: string;
  onSignOut: () => void;
  /** Avatar and the two buttons only. */
  collapsed?: boolean;
  className?: string;
};

const action = "focus-ring flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-ink-secondary hover:bg-overlay hover:text-ink";

/** The signed-in user at the bottom of the sidebar, with the way to change the password and to
 *  sign out. */
export function UserCard({ name, role, onSignOut, collapsed = false, className }: Props) {
  return (
    <div
      className={cn(
        "flex items-center gap-[10px] rounded-[14px] bg-overlay p-[10px]",
        collapsed && "flex-col px-[6px]",
        className
      )}
    >
      <Avatar name={name} size={32} />
      {!collapsed && (
        <div className="flex min-w-0 flex-1 flex-col">
          <span className="truncate text-label-m text-ink">{name}</span>
          <span className="truncate text-label-s capitalize text-ink-muted">{role}</span>
        </div>
      )}
      <Link to="/change-password" aria-label="Change password" title="Change password" className={action}>
        <Icon name="lock" size={16} />
      </Link>
      <button type="button" onClick={onSignOut} aria-label="Sign out" title="Sign out" className={action}>
        <Icon name="log-out" size={16} />
      </button>
    </div>
  );
}
