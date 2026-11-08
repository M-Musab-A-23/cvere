import { useEffect } from "react";
import { Outlet, useLocation } from "react-router-dom";
import { DEMO_HREF, DOCS, SITE_LINKS } from "../site";
import { Container } from "./Container";
import { Logo, SiteNav, SmartLink } from "./ui";

const footerLinks = [
  { to: DOCS.privacy, label: "Privacy" },
  { to: DOCS.fairness, label: "Fairness" },
  { to: DOCS.security, label: "Security" },
  { to: DOCS.evaluation, label: "Evaluation" },
  { to: DOCS.repo, label: "GitHub" },
];

/** Scrolls to the element a #hash in the address points at, because a router link to "/#x" does
 *  not do it by itself. */
function useHashScroll() {
  const { hash, pathname } = useLocation();
  useEffect(() => {
    if (!hash) return;
    const el = document.getElementById(decodeURIComponent(hash.slice(1)));
    if (!el) return;
    const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    el.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "start" });
  }, [hash, pathname]);
}

/** The public site: gradient page, floating glass nav, content, footer. */
export default function SiteLayout() {
  useHashScroll();
  return (
    <div className="bg-page flex flex-col">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:rounded-full focus:bg-action focus:px-4 focus:py-2 focus:text-label-m focus:text-ink-on-action"
      >
        Skip to content
      </a>
      <Container className="pt-6">
        <SiteNav links={SITE_LINKS} signIn={{ to: "/login" }} cta={{ to: DEMO_HREF, label: "Book a demo" }} />
      </Container>
      <main id="main" tabIndex={-1} className="flex-1 outline-none">
        <Outlet />
      </main>
      <footer className="mt-16">
        <Container className="flex flex-col gap-6 pb-10 pt-8 md:flex-row md:items-center md:justify-between">
          <div className="flex flex-col gap-2">
            <Logo />
            <p className="text-label-s text-ink-muted">
              <span className="hidden sm:inline">Final year project · BS Software Engineering · NUST SEECS</span>
              <span className="sm:hidden">© 2026 CVere · NUST SEECS final year project</span>
            </p>
          </div>
          <nav aria-label="Footer" className="flex flex-wrap gap-x-8 gap-y-2">
            {footerLinks.map((l) => (
              <SmartLink
                key={l.label}
                to={l.to}
                className="focus-ring rounded-sm text-body-s text-ink-secondary no-underline transition-colors duration-fast ease-out hover:text-ink"
              >
                {l.label}
              </SmartLink>
            ))}
          </nav>
        </Container>
      </footer>
    </div>
  );
}
