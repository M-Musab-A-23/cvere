import { useEffect } from "react";
import { useLocation } from "react-router-dom";
import { DEMO_HREF, DOCS, SITE_LINKS } from "../site";
import { Container } from "./Container";
import { PageTransition } from "./PageTransition";
import { Logo, SiteNav, SmartLink } from "./ui";

const footerLinks = [
  { to: DOCS.privacy, label: "Privacy" },
  { to: DOCS.fairness, label: "Fairness" },
  { to: DOCS.security, label: "Security" },
  { to: DOCS.evaluation, label: "Evaluation" },
  { to: DOCS.repo, label: "GitHub" },
];

/** Scrolls to the element a #hash in the address points at, because a router link to "/#x" does
 *  not do it by itself. When the link comes from another page, the new page only appears after the
 *  old one has faded out, so the element is waited for. */
function useHashScroll() {
  const { hash, pathname } = useLocation();
  useEffect(() => {
    if (!hash) return;
    const id = decodeURIComponent(hash.slice(1));
    const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    const scroll = () => {
      const el = document.getElementById(id);
      if (el) el.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "start" });
      return !!el;
    };
    if (scroll()) return;
    // Watch the page for the element instead of polling for a fixed time: on a slow device the old
    // page can take several seconds to leave and the new one to mount. The long limit only stops
    // the watching for an id that never appears.
    const observer = new MutationObserver(() => scroll() && observer.disconnect());
    observer.observe(document.body, { childList: true, subtree: true });
    const giveUp = window.setTimeout(() => observer.disconnect(), 20_000);
    return () => {
      observer.disconnect();
      window.clearTimeout(giveUp);
    };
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
        <PageTransition />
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
