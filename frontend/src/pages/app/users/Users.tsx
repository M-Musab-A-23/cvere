import { useState } from "react";
import { api } from "../../../api.js";
import { useAuth } from "../../../auth/AuthContext.jsx";
import { PageError } from "../../../components/app/PageError";
import { PageHeader } from "../../../components/app/PageHeader";
import { Button } from "../../../components/ui/Button";
import { Callout } from "../../../components/ui/Callout";
import { Modal } from "../../../components/ui/Modal";
import { Skeleton } from "../../../components/ui/Skeleton";
import { useToast } from "../../../components/ui/Toast";
import useLoad from "../../../utils/useLoad.js";
import { CreateUserForm, type NewUser } from "./CreateUserForm";
import { OnePassword, type Secret } from "./OnePassword";
import { UsersTable, type User, type UserAction } from "./UsersTable";

const CONFIRM: Record<UserAction, { title: string; body: (u: User) => string; label: string; danger: boolean; done: (u: User) => string }> = {
  deactivate: {
    title: "Deactivate this account",
    body: (u) => `${u.full_name} will be signed out and cannot sign in until an admin reactivates the account. Their history stays.`,
    label: "Deactivate",
    danger: true,
    done: (u) => `${u.full_name} was deactivated`,
  },
  reactivate: {
    title: "Reactivate this account",
    body: (u) => `${u.full_name} will be able to sign in again with their current password.`,
    label: "Reactivate",
    danger: false,
    done: (u) => `${u.full_name} was reactivated`,
  },
  reset: {
    title: "Reset this password",
    body: (u) => `A new one-time password replaces ${u.full_name}'s current one. It is shown once, and they must change it when they sign in.`,
    label: "Reset password",
    danger: true,
    done: (u) => `${u.full_name}'s password was reset`,
  },
};

/** /app/users (admins): the accounts, their roles and status. Every change that locks someone out or
 *  replaces a password asks first. */
export default function Users() {
  const { user: me } = useAuth();
  const { data: users, error, loading, reload, retry } = useLoad<User[]>(() => api.users() as Promise<User[]>, []);
  const [secret, setSecret] = useState<Secret | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [asking, setAsking] = useState<{ user: User; action: UserAction } | null>(null);
  const toast = useToast();

  async function run<T>(name: string, fn: () => Promise<T>): Promise<T | null> {
    setActionError(null);
    setBusy(name);
    try {
      return await fn();
    } catch (err) {
      setActionError((err as Error).message);
      return null;
    } finally {
      setBusy(null);
    }
  }

  async function create(form: NewUser): Promise<boolean> {
    const created = await run("create", () => api.createUser(form) as Promise<Secret>);
    if (!created) return false;
    setSecret(created);
    toast.show({ message: `Account created for ${form.full_name}` });
    reload();
    return true;
  }

  async function confirm() {
    if (!asking) return;
    const { user, action } = asking;
    const call =
      action === "deactivate" ? () => api.deactivateUser(user.id) : action === "reactivate" ? () => api.reactivateUser(user.id) : () => api.resetPassword(user.id);
    const result = await run(action, call as () => Promise<unknown>);
    if (result === null) return;
    if (action === "reset") setSecret(result as Secret);
    toast.show({ message: CONFIRM[action].done(user) });
    setAsking(null);
    reload();
  }

  async function changeRole(user: User, role: string) {
    if (await run(`role-${user.id}`, () => api.changeRole(user.id, role))) {
      toast.show({ message: `${user.full_name} is now ${role}` });
      reload();
    }
  }

  const prompt = asking ? CONFIRM[asking.action] : null;
  let body;
  if (loading && !users) {
    body = (
      <div role="status" aria-label="Loading users" className="glass-card flex flex-col gap-ds-sm p-ds-lg">
        {Array.from({ length: 4 }, (_, i) => (
          <Skeleton key={i} className="h-10 w-full" />
        ))}
      </div>
    );
  } else if (!users) {
    body = <PageError title="The users could not be loaded" message={error?.message} onRetry={retry} />;
  } else {
    body = <UsersTable users={users} meId={me?.id} busy={busy !== null} onRole={changeRole} onAction={(user, action) => setAsking({ user, action })} />;
  }

  return (
    <div className="flex min-w-0 flex-col gap-ds-md">
      <PageHeader overline="Admin" title="Users" description="Who can sign in, and with which role." />
      {secret && <OnePassword secret={secret} onDone={() => setSecret(null)} />}
      {actionError && !asking && (
        <Callout tone="danger" title="That did not work" role="alert">
          {actionError}
        </Callout>
      )}
      <CreateUserForm busy={busy === "create"} onCreate={create} />
      {body}
      <Modal open={asking !== null} title={prompt?.title ?? ""} onClose={() => busy === null && setAsking(null)}>
        {asking && prompt && (
          <>
            <p className="m-0 text-body-s text-ink-secondary">{prompt.body(asking.user)}</p>
            {actionError && (
              <Callout tone="danger" title="Nothing was changed" role="alert">
                {actionError}
              </Callout>
            )}
            <div className="flex flex-wrap justify-end gap-ds-xs">
              <Button variant="ghost" onClick={() => setAsking(null)} disabled={busy !== null}>
                Cancel
              </Button>
              <Button variant={prompt.danger ? "danger" : "primary"} loading={busy === asking.action} onClick={confirm}>
                {prompt.label}
              </Button>
            </div>
          </>
        )}
      </Modal>
    </div>
  );
}
