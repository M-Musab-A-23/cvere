import { useRef, useState, type FormEvent } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { homeFor, useAuth } from "../../auth/AuthContext.jsx";
import { Button, Icon, Input } from "../../components/ui";
import { AUTH_PATHS } from "./authMode";
import { FormNotice } from "./FormNotice";
import { validateSignIn, type FieldErrors } from "./validation";

const TOO_MANY = "Too many failed attempts. Try again in a few minutes.";

/** What to tell the person. A wrong password, an unknown email and a disabled account all come
 *  back from the server as the same 401, so the message never says which. */
export function signInMessage(err: unknown): string {
  const { status, message } = (err ?? {}) as { status?: number; message?: string };
  if (status === 429) return message || TOO_MANY;
  return message || "Could not sign in. Try again.";
}

/** The staff sign-in form. The session logic is the one the old login page had: useAuth().login,
 *  the redirect to /change-password, the page the visitor was heading to, and the "session ended"
 *  notice. */
export function SignInForm() {
  const { user, login, expired } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
  const [errors, setErrors] = useState<FieldErrors<"email" | "password">>({});
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const emailRef = useRef<HTMLInputElement>(null);
  const passwordRef = useRef<HTMLInputElement>(null);
  const from = (location.state as { from?: { pathname: string; search?: string } } | null)?.from;
  const target = from ? `${from.pathname}${from.search ?? ""}` : null;

  if (user && !busy) {
    return <Navigate to={user.must_change_password ? "/change-password" : (target ?? homeFor(user))} replace />;
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    const found = validateSignIn({ email, password });
    setErrors(found);
    if (found.email || found.password) {
      (found.email ? emailRef : passwordRef).current?.focus();
      return;
    }
    setBusy(true);
    try {
      const me = await login(email.trim(), password);
      navigate(me.must_change_password ? "/change-password" : (target ?? homeFor(me)), {
        replace: true,
        state: me.must_change_password ? { from } : undefined,
      });
    } catch (err) {
      setError(signInMessage(err));
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate aria-labelledby="signin-title" className="flex flex-col gap-ds-md">
      <div className="flex flex-col gap-[6px]">
        <h1 id="signin-title" className="text-h2 text-ink">
          Sign in
        </h1>
        <p className="text-body-s text-ink-muted">Staff access to your hiring workspace.</p>
      </div>
      {expired && !error && <FormNotice tone="info">Your session ended. Sign in again to continue.</FormNotice>}
      {error && <FormNotice tone="error">{error}</FormNotice>}
      <Input
        ref={emailRef}
        label="Work email"
        type="email"
        name="email"
        autoComplete="username"
        inputMode="email"
        spellCheck={false}
        autoCapitalize="none"
        placeholder="sara.khan@company.com"
        helper="Use the email your admin invited."
        error={errors.email}
        value={email}
        onChange={(e) => {
          setEmail(e.target.value);
          if (errors.email) setErrors((c) => ({ ...c, email: undefined }));
        }}
      />
      <Input
        ref={passwordRef}
        label="Password"
        type={show ? "text" : "password"}
        name="password"
        autoComplete="current-password"
        helper="At least 12 characters."
        error={errors.password}
        value={password}
        onChange={(e) => {
          setPassword(e.target.value);
          if (errors.password) setErrors((c) => ({ ...c, password: undefined }));
        }}
        trailing={
          <button
            type="button"
            onClick={() => setShow((s) => !s)}
            aria-label={show ? "Hide password" : "Show password"}
            className="focus-ring -my-[3px] -mr-1 ml-2 inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-ink-muted transition-colors duration-fast ease-out hover:text-ink"
          >
            <Icon name={show ? "eye-off" : "eye"} size={18} />
          </button>
        }
      />
      <Button type="submit" size="L" loading={busy} className="w-full">
        Sign in
      </Button>
      <p className="auth-switch flex flex-wrap gap-x-[6px] text-label-m">
        <span className="text-ink-muted">Need an account?</span>
        <Link
          to={AUTH_PATHS.request}
          state={location.state}
          className="focus-ring rounded-sm text-accent no-underline hover:text-accent-hover"
        >
          Request access
        </Link>
      </p>
    </form>
  );
}
