import { Badge, type BadgeTone } from "../../../components/ui/Badge";
import { Button } from "../../../components/ui/Button";
import { Select } from "../../../components/ui/Select";
import { formatDate } from "../../../utils/format.js";
import { ROLES } from "./CreateUserForm";
import { ScrollArea } from "../../../components/ui/ScrollArea";

export type User = {
  id: number;
  full_name: string;
  email: string;
  role: string;
  is_active: boolean;
  must_change_password: boolean;
  last_login_at?: string | null;
};

export type UserAction = "deactivate" | "reactivate" | "reset";

const ROLE_TONES: Record<string, BadgeTone> = { admin: "info", recruiter: "accent", interviewer: "neutral" };
const TH = "px-5 py-[10px] text-left text-label-s font-medium text-ink-muted";
const TD = "px-5 py-[14px] align-middle text-body-s text-ink-secondary";

type Props = {
  users: readonly User[];
  meId: number | undefined;
  busy: boolean;
  onRole: (user: User, role: string) => void;
  onAction: (user: User, action: UserAction) => void;
};

/** Every account with its role, status and last sign-in, and the actions an admin can take. An admin
 *  cannot deactivate themselves. */
export function UsersTable({ users, meId, busy, onRole, onAction }: Props) {
  return (
    <div className="glass-card overflow-hidden p-0">
      <ScrollArea label="Users, scrolls sideways">
        <table className="w-full min-w-[880px] border-collapse text-left">
          <caption className="sr-only">Users</caption>
          <thead>
            <tr className="border-b border-line-subtle bg-overlay">
              <th scope="col" className={TH}>Name</th>
              <th scope="col" className={TH}>Email</th>
              <th scope="col" className={TH}>Role</th>
              <th scope="col" className={TH}>Status</th>
              <th scope="col" className={TH}>Last sign-in</th>
              <th scope="col" className={TH}>
                <span className="sr-only">Actions</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {users.map((user) => {
              const self = user.id === meId;
              return (
                <tr key={user.id} className="border-b border-line-subtle transition-colors duration-fast last:border-b-0 hover:bg-overlay">
                  <td className={`${TD} font-medium text-ink`}>
                    {user.full_name}
                    {self && <span className="ml-1 text-label-s text-ink-muted">(you)</span>}
                  </td>
                  <td className={TD}>{user.email}</td>
                  <td className={TD}>
                    <div className="flex items-center gap-ds-xs">
                      <Badge tone={ROLE_TONES[user.role] ?? "neutral"}>{ROLES.find((r) => r.value === user.role)?.label ?? user.role}</Badge>
                      <Select
                        aria-label={`Role of ${user.full_name}`}
                        value={user.role}
                        disabled={busy}
                        onChange={(e) => onRole(user, e.target.value)}
                        options={ROLES}
                        className="w-40"
                      />
                    </div>
                  </td>
                  <td className={TD}>
                    <span className="flex flex-wrap gap-1">
                      <Badge tone={user.is_active ? "success" : "neutral"}>{user.is_active ? "Active" : "Deactivated"}</Badge>
                      {user.must_change_password && <Badge tone="warning">Password not changed</Badge>}
                    </span>
                  </td>
                  <td className={TD}>{user.last_login_at ? formatDate(user.last_login_at) : "Never"}</td>
                  <td className={TD}>
                    <div className="flex flex-wrap justify-end gap-1">
                      {user.is_active ? (
                        <Button
                          variant="ghost"
                          disabled={self || busy}
                          title={self ? "You cannot deactivate yourself" : undefined}
                          aria-label={`Deactivate ${user.full_name}`}
                          onClick={() => onAction(user, "deactivate")}
                        >
                          Deactivate
                        </Button>
                      ) : (
                        <Button variant="ghost" disabled={busy} aria-label={`Reactivate ${user.full_name}`} onClick={() => onAction(user, "reactivate")}>
                          Reactivate
                        </Button>
                      )}
                      <Button variant="ghost" disabled={busy} aria-label={`Reset password for ${user.full_name}`} onClick={() => onAction(user, "reset")}>
                        Reset password
                      </Button>
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </ScrollArea>
    </div>
  );
}
