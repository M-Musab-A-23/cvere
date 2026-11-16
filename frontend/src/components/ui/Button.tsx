import { forwardRef, type ButtonHTMLAttributes, type ReactNode } from "react";
import type { LinkProps } from "react-router-dom";
import { cn } from "../../utils/cn";
import { Icon, type IconName } from "./Icon";
import { SmartLink } from "./SmartLink";

export type ButtonVariant = "primary" | "secondary" | "ghost" | "danger";
export type ButtonSize = "M" | "L";

// Primary is a solid pill: white on dark surfaces, ink on cards (the token swaps with .on-card).
// No gradients, glows or shadows on any button.
const variants: Record<ButtonVariant, string> = {
  primary: "bg-action text-ink-on-action hover:bg-action-hover",
  secondary: "bg-glass text-ink border border-line-strong backdrop-blur-[10px] hover:bg-overlay",
  ghost: "text-ink-secondary hover:bg-overlay",
  danger:
    "bg-tint-danger-bg border border-tint-danger-border text-status-danger hover:bg-tint-danger-border",
};

const sizes: Record<ButtonSize, string> = {
  M: "px-ds-md py-ds-xs text-[14px]",
  L: "px-ds-lg py-ds-sm text-[16px]",
};

export function buttonClasses(variant: ButtonVariant, size: ButtonSize, extra?: string) {
  return cn(
    "focus-ring inline-flex select-none items-center justify-center gap-ds-xs whitespace-nowrap rounded-full font-body font-semibold leading-[1.3] no-underline max-sm:min-h-10",
    "transition-colors duration-fast ease-out disabled:cursor-not-allowed disabled:opacity-50 aria-disabled:cursor-not-allowed aria-disabled:opacity-50",
    variants[variant],
    sizes[size],
    extra
  );
}

type Common = {
  variant?: ButtonVariant;
  size?: ButtonSize;
  icon?: IconName;
  children: ReactNode;
};

type ButtonProps = Common & ButtonHTMLAttributes<HTMLButtonElement> & { loading?: boolean };

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { variant = "primary", size = "M", icon, loading = false, className, children, disabled, type = "button", ...rest },
  ref
) {
  return (
    <button
      ref={ref}
      type={type}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      className={buttonClasses(variant, size, className)}
      {...rest}
    >
      {icon && <Icon name={icon} size={size === "L" ? 18 : 16} />}
      {children}
    </button>
  );
});

type ButtonLinkProps = Common & Omit<LinkProps, "to"> & { to: string };

/** A link (route or web address) that looks like a Button. */
export function ButtonLink({ variant = "primary", size = "M", icon, className, children, ...rest }: ButtonLinkProps) {
  return (
    <SmartLink className={buttonClasses(variant, size, className)} {...rest}>
      {icon && <Icon name={icon} size={size === "L" ? 18 : 16} />}
      {children}
    </SmartLink>
  );
}

type IconButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  icon: IconName;
  /** Required: an icon-only button has no visible name. */
  "aria-label": string;
};

/** The 40px glass icon button. */
export const IconButton = forwardRef<HTMLButtonElement, IconButtonProps>(function IconButton(
  { icon, className, type = "button", ...rest },
  ref
) {
  return (
    <button
      ref={ref}
      type={type}
      className={cn(
        "focus-ring inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-[12px] border border-line-strong bg-glass text-ink backdrop-blur-[10px]",
        "transition-colors duration-fast ease-out hover:bg-overlay disabled:cursor-not-allowed disabled:opacity-50",
        className
      )}
      {...rest}
    >
      <Icon name={icon} size={20} />
    </button>
  );
});

type TextLinkProps = Omit<LinkProps, "to"> & { to: string; icon?: IconName };

/** Accent text link with an arrow, e.g. "View evidence". */
export function TextLink({ icon = "arrow-right", className, children, ...rest }: TextLinkProps) {
  return (
    <SmartLink
      className={cn(
        "focus-ring inline-flex items-center gap-[6px] rounded-sm font-body text-[14px] font-semibold leading-[1.3] text-accent no-underline",
        "transition-colors duration-fast ease-out hover:text-accent-hover",
        className
      )}
      {...rest}
    >
      {children}
      <Icon name={icon} size={16} />
    </SmartLink>
  );
}
