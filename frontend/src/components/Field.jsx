import { useId } from "react";

// A labelled input, textarea or select. The error is linked with aria-describedby.
export default function Field({
  label,
  as = "input",
  error,
  hint,
  optional = false,
  required = false,
  className = "",
  children,
  ...rest
}) {
  const id = useId();
  const hintId = hint ? `${id}-hint` : undefined;
  const errorId = error ? `${id}-error` : undefined;
  const describedBy = [hintId, errorId].filter(Boolean).join(" ") || undefined;
  const Control = as;
  return (
    <div className={`field ${className}`.trim()}>
      <label htmlFor={id}>
        {label}
        {optional && <span className="optional"> (optional)</span>}
        {required && <span className="required-mark"> (required)</span>}
      </label>
      {hint && (
        <span id={hintId} className="hint">
          {hint}
        </span>
      )}
      <Control id={id} aria-invalid={error ? "true" : undefined} aria-describedby={describedBy} {...rest}>
        {children}
      </Control>
      {error && (
        <p id={errorId} className="field-error">
          {error}
        </p>
      )}
    </div>
  );
}

export function Checkbox({ label, error, children, ...rest }) {
  const id = useId();
  const errorId = error ? `${id}-error` : undefined;
  return (
    <div className="field">
      <div className="check">
        <input
          id={id}
          type="checkbox"
          aria-invalid={error ? "true" : undefined}
          aria-describedby={errorId}
          {...rest}
        />
        <label htmlFor={id}>{label}</label>
      </div>
      {error && (
        <p id={errorId} className="field-error">
          {error}
        </p>
      )}
      {children}
    </div>
  );
}
