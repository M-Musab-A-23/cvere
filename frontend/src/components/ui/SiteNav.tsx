import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { SmartLink } from "./SmartLink";
import { cn } from "../../utils/cn";
import { ButtonLink } from "./Button";
import { Icon } from "./Icon";
import { Logo } from "./Logo";

export type SiteLink = { to: string; label: string };

type Props = {
  links: SiteLink[];
  signIn: { to: string; label?: string };
  cta: { to: string; label: string };
  className?: string;
};

/** The floating glass pill at the top of the public site. Below the md breakpoint the links move
 *  into a menu sheet opened from the pill. */
export function SiteNav({ links, signIn, cta, className }: Props) {
  const [open, setOpen] = useState(false);
  const toggle = useRef<HTMLButtonElement>(null);
  const sheet = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setOpen(false);
        toggle.current?.focus();
      }
    };
    document.addEventListener("keydown", onKey);
    sheet.current?.querySelector<HTMLElement>("a")?.focus();
    return () => document.removeEventListener("keydown", onKey);
  }, [open]);

  return (
    <header className={cn("relative z-30 w-full", className)}>
      <div className="glass-panel flex h-16 items-center justify-between !rounded-full py-3 pl-6 pr-3">
        <Link to="/" aria-label="CVere home" className="focus-ring rounded-sm no-underline">
          <Logo />
        </Link>
        <nav aria-label="Main" className="hidden items-center gap-8 md:flex">
          {links.map((l) => (
            <SmartLink
              key={l.to + l.label}
              to={l.to}
              className="focus-ring whitespace-nowrap rounded-sm text-label-m text-ink-secondary no-underline transition-colors duration-fast ease-out hover:text-ink"
            >
              {l.label}
            </SmartLink>
          ))}
        </nav>
        <div className="hidden items-center gap-[10px] md:flex">
          <ButtonLink variant="ghost" to={signIn.to}>
            {signIn.label ?? "Sign in"}
          </ButtonLink>
          <ButtonLink to={cta.to}>{cta.label}</ButtonLink>
        </div>
        <button
          ref={toggle}
          type="button"
          aria-label={open ? "Close menu" : "Open menu"}
          aria-expanded={open}
          aria-controls="site-menu"
          onClick={() => setOpen((v) => !v)}
          className="focus-ring flex h-10 w-10 items-center justify-center rounded-full bg-overlay text-ink md:hidden"
        >
          <Icon name={open ? "x" : "menu"} size={20} />
        </button>
      </div>
      {open && (
        <div
          id="site-menu"
          ref={sheet}
          className="glass-panel absolute inset-x-0 top-[72px] flex flex-col gap-1 !rounded-card p-ds-md md:hidden"
        >
          {links.map((l) => (
            <SmartLink
              key={l.to + l.label}
              to={l.to}
              onClick={() => setOpen(false)}
              className="focus-ring rounded-[12px] px-ds-sm py-3 text-label-m text-ink no-underline hover:bg-overlay"
            >
              {l.label}
            </SmartLink>
          ))}
          <div className="mt-2 flex flex-col gap-2 border-t border-line-subtle pt-3">
            <ButtonLink variant="secondary" to={signIn.to} onClick={() => setOpen(false)}>
              {signIn.label ?? "Sign in"}
            </ButtonLink>
            <ButtonLink to={cta.to} onClick={() => setOpen(false)}>
              {cta.label}
            </ButtonLink>
          </div>
        </div>
      )}
    </header>
  );
}
