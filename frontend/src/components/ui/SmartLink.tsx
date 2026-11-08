import { forwardRef, type AnchorHTMLAttributes } from "react";
import { Link, type LinkProps } from "react-router-dom";

/** True for a web address or mailto: link, false for a route inside the app. */
export function isExternal(to: string): boolean {
  return /^(https?:|mailto:|tel:)/i.test(to);
}

type Props = Omit<LinkProps, "to"> & { to: string } & Omit<AnchorHTMLAttributes<HTMLAnchorElement>, "href">;

/** A router Link for routes and a plain anchor for web addresses. Web addresses open in a new
 *  tab, and say so to screen readers. */
export const SmartLink = forwardRef<HTMLAnchorElement, Props>(function SmartLink(
  { to, children, ...rest },
  ref
) {
  if (isExternal(to)) {
    const web = /^https?:/i.test(to);
    // Router-only props must not reach a plain anchor.
    const anchor: Record<string, unknown> = { ...rest };
    for (const key of ["replace", "state", "preventScrollReset", "relative", "reloadDocument", "viewTransition"]) {
      delete anchor[key];
    }
    return (
      <a
        ref={ref}
        href={to}
        target={web ? "_blank" : undefined}
        rel={web ? "noreferrer noopener" : undefined}
        {...(anchor as AnchorHTMLAttributes<HTMLAnchorElement>)}
      >
        {children}
        {web && <span className="sr-only"> (opens in a new tab)</span>}
      </a>
    );
  }
  return (
    <Link ref={ref} to={to} {...rest}>
      {children}
    </Link>
  );
});
