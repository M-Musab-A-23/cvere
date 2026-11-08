import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { Outlet, useLocation, useNavigate } from "react-router-dom";
import Alert from "../components/Alert.jsx";
import { Loading } from "../components/Spinner.jsx";
import { api, hasSessionHint, setAuthHandlers } from "../api.js";
import { Redirect } from "../components/Redirect.tsx";

const AuthContext = createContext(null);

export function useAuth() {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth must be used inside AuthProvider");
  return value;
}

export const STAFF = ["admin", "recruiter"];

// Where a user lands after logging in when they did not come from a page.
export function homeFor(user) {
  return STAFF.includes(user?.role) ? "/recruiter" : "/recruiter/jobs";
}

// Holds the logged-in user. The first thing it does is ask the server who the cookie belongs to.
// Any 401 from any call clears the user, which sends protected pages to /login (and back after).
export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [expired, setExpired] = useState(false);
  const navigate = useNavigate();

  useEffect(() => {
    let cancelled = false;
    // No login cookie: signed out, and nothing to ask the server. A stale cookie (an expired
    // session) still gets the call, and its 401 is handled below as before.
    if (!hasSessionHint()) {
      setLoading(false);
      return;
    }
    api
      .me()
      .then((me) => !cancelled && setUser(me))
      .catch(() => !cancelled && setUser(null))
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    setAuthHandlers({
      onUnauthorized: () => {
        setUser((current) => {
          if (current) setExpired(true);
          return null;
        });
      },
      onPasswordChange: () => navigate("/change-password"),
    });
    return () => setAuthHandlers({});
  }, [navigate]);

  const login = useCallback(async (email, password) => {
    const me = await api.login(email, password);
    setExpired(false);
    setUser(me);
    return me;
  }, []);

  const logout = useCallback(async () => {
    try {
      await api.logout();
    } catch {
      // The session may already be gone; either way this browser is logged out.
    }
    setExpired(false);
    setUser(null);
  }, []);

  const refresh = useCallback(async () => setUser(await api.me()), []);

  const value = useMemo(
    () => ({ user, loading, expired, login, logout, refresh }),
    [user, loading, expired, login, logout, refresh]
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

// Protects routes. Without a login: to /login, remembering where the visitor was going. With a
// password that must be changed first: to /change-password. With the wrong role: says so.
export function RequireAuth({ roles, children }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) return <Loading />;
  if (!user) return <Redirect to="/login" state={{ from: location }} />;
  if (user.must_change_password && location.pathname !== "/change-password") {
    return <Redirect to="/change-password" state={{ from: location }} />;
  }
  if (roles && !roles.includes(user.role)) {
    return (
      <main className="page page--narrow">
        <Alert variant="error" title="You do not have access to this page">
          Your role is {user.role}. Ask an administrator if you need more access.
        </Alert>
      </main>
    );
  }
  return children ?? <Outlet />;
}
