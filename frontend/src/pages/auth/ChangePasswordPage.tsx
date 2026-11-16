import { useState, type FormEvent } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { api } from "../../api.js";
import { homeFor, useAuth } from "../../auth/AuthContext.jsx";
import { Button } from "../../components/ui/Button";
import { Callout } from "../../components/ui/Callout";
import { Input } from "../../components/ui/Input";
import { Logo } from "../../components/ui/Logo";

export const MIN_PASSWORD = 10;

/** /change-password: at the first sign-in (the password an admin gave must be replaced) and any
 *  time after. */
export default function ChangePasswordPage() {
  const { user, refresh, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation() as ReturnType<typeof useLocation> & { state?: { from?: { pathname: string; search?: string } } };
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [again, setAgain] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);
  const forced = Boolean(user?.must_change_password);

  const tooShort = next.length > 0 && next.length < MIN_PASSWORD;
  const mismatch = again.length > 0 && again !== next;

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (tooShort || mismatch || !next) return;
    setError(null);
    setBusy(true);
    try {
      await api.changePassword(current, next);
      await refresh();
      setDone(true);
      const from = location.state?.from;
      if (forced) navigate(from ? `${from.pathname}${from.search ?? ""}` : homeFor(user), { replace: true });
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="ds flex min-h-dvh items-center justify-center bg-canvas bg-[image:var(--page-gradient)] p-4 font-body text-ink">
      <form className="glass-card flex w-full max-w-md flex-col gap-ds-md !rounded-panel p-ds-lg" onSubmit={submit} noValidate aria-label="Change your password">
        <Logo />
        <h1 className="text-h3 text-ink">Change your password</h1>
        {forced && (
          <Callout tone="info" title="Choose your own password">
            Your password was set by an administrator. Choose your own before you continue.
          </Callout>
        )}
        {error && (
          <Callout tone="danger" title="The password was not changed" role="alert">
            {error}
          </Callout>
        )}
        {done && !forced && (
          <Callout tone="success" title="Password changed" role="status">
            Your other sessions were signed out.
          </Callout>
        )}
        <Input label="Current password" type="password" autoComplete="current-password" required value={current} onChange={(e) => setCurrent(e.target.value)} />
        <Input
          label="New password"
          type="password"
          autoComplete="new-password"
          required
          helper={`At least ${MIN_PASSWORD} characters.`}
          value={next}
          onChange={(e) => setNext(e.target.value)}
          error={tooShort ? `Use at least ${MIN_PASSWORD} characters (${next.length} so far).` : undefined}
        />
        <Input
          label="Repeat the new password"
          type="password"
          autoComplete="new-password"
          required
          value={again}
          onChange={(e) => setAgain(e.target.value)}
          error={mismatch ? "The two new passwords are not the same." : undefined}
        />
        <div className="flex flex-wrap gap-ds-xs">
          <Button type="submit" loading={busy} disabled={!current || !next || !again || tooShort || mismatch}>
            Change password
          </Button>
          {forced ? (
            <Button variant="ghost" onClick={logout}>
              Sign out
            </Button>
          ) : (
            <Button variant="ghost" onClick={() => navigate(-1)}>
              Back
            </Button>
          )}
        </div>
      </form>
    </main>
  );
}
