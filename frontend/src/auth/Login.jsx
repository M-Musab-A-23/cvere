import { useState } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";
import Alert from "../components/Alert.jsx";
import Button from "../components/Button.jsx";
import Field from "../components/Field.jsx";
import { homeFor, useAuth } from "./AuthContext.jsx";

export default function Login() {
  const { user, login, expired } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const from = location.state?.from;
  const target = from ? `${from.pathname}${from.search ?? ""}` : null;

  if (user && !busy) {
    return <Navigate to={user.must_change_password ? "/change-password" : (target ?? homeFor(user))} replace />;
  }

  async function submit(event) {
    event.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const me = await login(email.trim(), password);
      navigate(me.must_change_password ? "/change-password" : (target ?? homeFor(me)), {
        replace: true,
        state: me.must_change_password ? { from } : undefined,
      });
    } catch (err) {
      setError(err.message || "Could not log in.");
      setBusy(false);
    }
  }

  return (
    <main className="login">
      <form className="login__card card" onSubmit={submit} noValidate>
        <h1>CVere</h1>
        <p className="muted">Sign in to the recruiter workspace.</p>
        {expired && !error && <Alert variant="info">Your session ended. Sign in again to continue.</Alert>}
        {error && <Alert variant="error">{error}</Alert>}
        <Field
          label="Email"
          type="email"
          autoComplete="username"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          autoFocus
        />
        <Field
          label="Password"
          type="password"
          autoComplete="current-password"
          required
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        <Button type="submit" busy={busy} disabled={!email.trim() || !password}>
          Sign in
        </Button>
        <p className="muted login__note">
          Applying for a job? Go to the <a href="/careers">careers page</a>.
        </p>
      </form>
    </main>
  );
}
