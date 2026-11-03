// variant: error | warning | success | info. Errors are announced immediately.
export default function Alert({ variant = "info", title, children, ...rest }) {
  return (
    <div className={`alert alert--${variant}`} role={variant === "error" ? "alert" : "status"} {...rest}>
      {title && (
        <p>
          <strong>{title}</strong>
        </p>
      )}
      {children}
    </div>
  );
}
