import { useCallback, useEffect, useRef, useState, useSyncExternalStore, type ReactNode } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { Badge, Logo, Segmented } from "../../components/ui";
import {
  announcementFor,
  AUTH_PATHS,
  bladeTransform,
  innerTransform,
  modeForPath,
  type AuthMode,
} from "./authMode";
import { RequestAccessForm } from "./RequestAccessForm";
import { SignInForm } from "./SignInForm";
import "./auth.css";

// A little longer than the 600ms slide: if the transition end event never arrives (a background
// tab), focus still moves.
const TRANSITION_FALLBACK_MS = 750;

function useMediaQuery(query: string, fallback: boolean): boolean {
  const subscribe = useCallback(
    (notify: () => void) => {
      const list = window.matchMedia?.(query);
      list?.addEventListener?.("change", notify);
      return () => list?.removeEventListener?.("change", notify);
    },
    [query]
  );
  return useSyncExternalStore(
    subscribe,
    () => window.matchMedia?.(query).matches ?? fallback,
    () => fallback
  );
}

function BladeCopy({
  mode,
  visible,
  overline,
  headline,
  children,
}: {
  mode: AuthMode;
  visible: boolean;
  overline: string;
  headline: [string, string];
  children: string;
}) {
  return (
    <div className={`auth-copy auth-copy--${mode}`} data-visible={visible} aria-hidden={visible ? undefined : true}>
      <p className="text-overline text-accent">{overline}</p>
      <p className="auth-copy__headline font-heading font-medium leading-[1.1] tracking-[-0.02em] text-ink">
        {headline[0]}
        <br />
        {headline[1]}
      </p>
      <p className="auth-copy__body font-body leading-[1.55] text-ink-secondary">{children}</p>
      <div className="flex gap-2">
        <Badge tone="info">Blind by default</Badge>
        <Badge tone="info">Runs on your servers</Badge>
      </div>
    </div>
  );
}

function FormPane({
  mode,
  active,
  paneRef,
  children,
}: {
  mode: AuthMode;
  active: boolean;
  paneRef: React.RefObject<HTMLDivElement>;
  children: ReactNode;
}) {
  // The side that is not showing cannot be focused or read: inert and aria-hidden.
  const hiddenProps = active ? {} : { inert: "", "aria-hidden": true };
  return (
    <div ref={paneRef} className={`auth-form auth-form--${mode}`} data-active={active} {...hiddenProps}>
      {children}
    </div>
  );
}

/** Sign in at /login and request access at /register. One component for both routes, so the URL
 *  changing slides the blade instead of remounting the page. */
export default function AuthPage() {
  const location = useLocation();
  const navigate = useNavigate();
  const mode = modeForPath(location.pathname);
  const reduced = useMediaQuery("(prefers-reduced-motion: reduce)", false);
  const desktop = useMediaQuery("(min-width: 768px)", true);
  const instant = reduced || !desktop;

  // The mode the blade last came to rest at. While it differs from the URL's mode, the blade is
  // sliding and both copies stay in the DOM for the clip to reveal or hide.
  const [settled, setSettled] = useState<AuthMode>(mode);
  const resting = instant ? mode : settled;
  const [announcement, setAnnouncement] = useState("");
  const signInPane = useRef<HTMLDivElement>(null);
  const requestPane = useRef<HTMLDivElement>(null);
  const previous = useRef<AuthMode | null>(null);
  const finishSlide = useRef<(() => void) | null>(null);

  const focusFirstField = useCallback((target: AuthMode) => {
    const pane = target === "request" ? requestPane.current : signInPane.current;
    pane?.querySelector<HTMLInputElement>("input:not([disabled])")?.focus();
  }, []);

  // On load the first field of the form that is showing takes focus. After a switch it takes
  // focus when the blade has stopped (at once when there is no slide), and the change is announced.
  useEffect(() => {
    if (previous.current === null || previous.current === mode) {
      previous.current = mode;
      focusFirstField(mode);
      return;
    }
    previous.current = mode;
    setAnnouncement(announcementFor(mode));
    let done = false;
    const finish = () => {
      if (done) return;
      done = true;
      setSettled(mode);
      focusFirstField(mode);
    };
    if (instant) {
      finish();
      return;
    }
    finishSlide.current = finish;
    const timer = window.setTimeout(finish, TRANSITION_FALLBACK_MS);
    return () => {
      done = true;
      finishSlide.current = null;
      window.clearTimeout(timer);
    };
    // Only a change of mode should run this.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mode]);

  const bladeEnded = (event: React.TransitionEvent<HTMLDivElement>) => {
    if (event.target === event.currentTarget && event.propertyName === "transform") {
      finishSlide.current?.();
    }
  };

  return (
    <div className="bg-page flex flex-col px-ds-md pb-12 pt-6 sm:px-6 md:pt-12">
      <header className="mx-auto flex w-[min(1120px,100%)] items-center justify-between">
        <Link to="/" className="focus-ring flex rounded-sm no-underline" aria-label="CVere home">
          <Logo />
        </Link>
        <Link
          to="/careers"
          className="focus-ring rounded-sm text-label-m text-ink-secondary no-underline transition-colors duration-fast ease-out hover:text-ink"
        >
          Back to careers
        </Link>
      </header>

      <main id="main" className="mt-8 md:mt-[50px]">
        <section className="glass-card auth-card" data-mode={mode} aria-label="Account access">
          <div className="auth-switcher">
            <Segmented
              aria-label="Account access"
              options={[
                { value: "signin", label: "Sign in" },
                { value: "request", label: "Request access" },
              ]}
              value={mode}
              onChange={(next) => navigate(AUTH_PATHS[next], { state: location.state })}
            />
          </div>

          <FormPane mode="signin" active={mode === "signin"} paneRef={signInPane}>
            <SignInForm />
          </FormPane>
          <FormPane mode="request" active={mode === "request"} paneRef={requestPane}>
            <RequestAccessForm />
          </FormPane>

          <div className="auth-blade on-dark" style={{ transform: bladeTransform(mode) }} onTransitionEnd={bladeEnded}>
            <svg className="auth-blade__seams" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true" focusable="false">
              <line x1="0" y1="0" x2="8.4" y2="100" />
              <line x1="91.6" y1="0" x2="100" y2="100" />
            </svg>
            <div className="auth-blade__inner" style={{ transform: innerTransform(mode) }}>
              <BladeCopy
                mode="signin"
                visible={mode === "signin" || resting === "signin"}
                overline="WELCOME BACK"
                headline={["Pick up where", "you left off."]}
              >
                Your shortlists, notes and open decisions are exactly where you left them.
              </BladeCopy>
              <BladeCopy
                mode="request"
                visible={mode === "request" || resting === "request"}
                overline="REQUEST ACCESS"
                headline={["Start with", "evidence."]}
              >
                An admin sets up your account and role. Names stay hidden until a person chooses to reveal them.
              </BladeCopy>
            </div>
          </div>
        </section>
      </main>

      <div role="status" aria-live="polite" className="sr-only">
        {announcement}
      </div>
    </div>
  );
}
