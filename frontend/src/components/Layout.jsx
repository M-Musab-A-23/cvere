import { Link, NavLink, Outlet } from "react-router-dom";

// The public careers site: its own header, no login.
export default function Layout() {
  return (
    <>
      <header className="site-header">
        <div className="site-header__inner">
          <Link to="/careers" className="brand">
            CVere Careers
          </Link>
          <nav className="site-nav" aria-label="Main">
            <NavLink to="/careers">Careers</NavLink>
            <NavLink to="/recruiter">Staff sign in</NavLink>
          </nav>
        </div>
      </header>
      <main className="page">
        <Outlet />
      </main>
    </>
  );
}
