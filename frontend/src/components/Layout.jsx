import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import QueueIndicator from "./QueueIndicator.jsx";

export default function Layout() {
  const recruiter = useLocation().pathname.startsWith("/recruiter");
  return (
    <>
      <header className="site-header">
        <div className="site-header__inner">
          <Link to="/careers" className="brand">
            CVere Careers
          </Link>
          <nav className="site-nav" aria-label="Main">
            <NavLink to="/careers">Careers</NavLink>
            <NavLink to="/recruiter/jobs">Recruiter</NavLink>
          </nav>
        </div>
        {recruiter && (
          <div className="demo-note" role="note">
            Demo mode: no login
            <QueueIndicator />
          </div>
        )}
      </header>
      <main className="page">
        <Outlet />
      </main>
    </>
  );
}
