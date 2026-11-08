import { NavLink } from "react-router-dom";
import { STAFF, useAuth } from "../auth/AuthContext.jsx";
import { PageTransition } from "./PageTransition.tsx";
import QueueIndicator from "./QueueIndicator.jsx";

const ROLE_LABELS = { admin: "Admin", recruiter: "Recruiter", interviewer: "Interviewer" };

// The recruiter workspace: a sidebar, and a top bar with the queue, who is logged in and logout.
export default function WorkspaceLayout() {
  const { user, logout } = useAuth();
  const staff = STAFF.includes(user.role);
  return (
    <div className="workspace">
      <aside className="sidebar">
        <div className="sidebar__brand">CVere</div>
        <nav aria-label="Workspace">
          {staff && (
            <NavLink to="/recruiter" end>
              Dashboard
            </NavLink>
          )}
          <NavLink to="/recruiter/jobs">Jobs</NavLink>
          <NavLink to="/recruiter/interviews">My interviews</NavLink>
          {user.role === "admin" && <NavLink to="/recruiter/approvals">Approvals</NavLink>}
          {staff && <NavLink to="/recruiter/reviews">Review requests</NavLink>}
          {staff && <NavLink to="/recruiter/activity">Activity</NavLink>}
          {user.role === "admin" && <NavLink to="/recruiter/fairness">Fairness</NavLink>}
          {user.role === "admin" && <NavLink to="/recruiter/retention">Data retention</NavLink>}
          {user.role === "admin" && <NavLink to="/recruiter/users">Users</NavLink>}
        </nav>
      </aside>
      <div className="workspace__main">
        <header className="topbar">
          <QueueIndicator />
          <div className="topbar__user">
            <span className="topbar__name">{user.full_name}</span>
            <span className="badge badge--info">{ROLE_LABELS[user.role] ?? user.role}</span>
            <NavLink to="/change-password" className="link-button">
              Password
            </NavLink>
            <button type="button" className="btn btn--secondary btn--small" onClick={logout}>
              Log out
            </button>
          </div>
        </header>
        <main className="page workspace__page">
          <PageTransition />
        </main>
      </div>
    </div>
  );
}
