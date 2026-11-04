import { useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import Alert from "../components/Alert.jsx";
import Button from "../components/Button.jsx";
import Field from "../components/Field.jsx";
import { api } from "../api.js";
import { homeFor, useAuth } from "./AuthContext.jsx";

export const MIN_PASSWORD = 10;

// Used at the first login (the password an admin gave must be replaced) and any time after.
export default function ChangePassword() {
  const { user, refresh, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [again, setAgain] = useState("");
  const [error, setError] = useState(null);
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);
  const forced = user?.must_change_password;

  const tooShort = next && next.length < MIN_PASSWORD;
  const mismatch = again && again !== next;

  async function submit(event) {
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
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="login">
      <form className="login__card card" onSubmit={submit} noValidate>
        <h1>Change your password</h1>
        {forced && (
          <Alert variant="info">
            Your password was set by an administrator. Choose your own before you continue.
          </Alert>
        )}
        {error && <Alert variant="error">{error}</Alert>}
        {done && !forced && (
          <Alert variant="success">Password changed. Your other sessions were signed out.</Alert>
        )}
        <Field
          label="Current password"
          type="password"
          autoComplete="current-password"
          required
          value={current}
          onChange={(e) => setCurrent(e.target.value)}
        />
        <Field
          label="New password"
          type="password"
          autoComplete="new-password"
          required
          hint={`At least ${MIN_PASSWORD} characters.`}
          value={next}
          onChange={(e) => setNext(e.target.value)}
          error={tooShort ? `Use at least ${MIN_PASSWORD} characters (${next.length} so far).` : undefined}
        />
        <Field
          label="Repeat the new password"
          type="password"
          autoComplete="new-password"
          required
          value={again}
          onChange={(e) => setAgain(e.target.value)}
          error={mismatch ? "The two new passwords are not the same." : undefined}
        />
        <div className="btn-row">
          <Button type="submit" busy={busy} disabled={!current || !next || !again || tooShort || mismatch}>
            Change password
          </Button>
          {forced ? (
            <Button variant="secondary" onClick={logout}>
              Sign out
            </Button>
          ) : (
            <Button variant="secondary" onClick={() => navigate(-1)}>
              Back
            </Button>
          )}
        </div>
      </form>
    </main>
  );
}
