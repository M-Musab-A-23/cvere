import { Link } from "react-router-dom";
import Spinner from "./Spinner.jsx";

// variant: primary | secondary | danger. Pass `to` to render a link styled as a button.
export default function Button({
  variant = "primary",
  small = false,
  busy = false,
  to,
  className = "",
  children,
  disabled,
  type = "button",
  ...rest
}) {
  const classes = ["btn", variant !== "primary" && `btn--${variant}`, small && "btn--small", className]
    .filter(Boolean)
    .join(" ");
  if (to) {
    return (
      <Link to={to} className={classes} {...rest}>
        {children}
      </Link>
    );
  }
  return (
    <button type={type} className={classes} disabled={disabled || busy} aria-busy={busy || undefined} {...rest}>
      {busy && <Spinner />}
      {children}
    </button>
  );
}
