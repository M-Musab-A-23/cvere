import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useLocation } from "react-router-dom";
import { Button, Input } from "../../components/ui";
import { ACCESS_EMAIL, buildAccessMailto } from "./accessRequest";
import { AUTH_PATHS } from "./authMode";
import { FormNotice } from "./FormNotice";
import { validateAccessRequest, type FieldErrors } from "./validation";

function openMailClient(href: string) {
  window.location.href = href;
}

/** Request access. There is no endpoint for it: an admin creates the account. A valid request
 *  opens a prepared email, and the address is shown to copy for anyone without an email app. Nothing
 *  is stored or sent from here. */
export function RequestAccessForm({ openMail = openMailClient }: { openMail?: (href: string) => void }) {
  const location = useLocation();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [errors, setErrors] = useState<FieldErrors<"name" | "email">>({});
  const [sent, setSent] = useState(false);
  const [copy, setCopy] = useState<"idle" | "copied" | "failed">("idle");
  const nameRef = useRef<HTMLInputElement>(null);
  const emailRef = useRef<HTMLInputElement>(null);
  const timer = useRef<number>();

  useEffect(() => () => window.clearTimeout(timer.current), []);

  const href = buildAccessMailto({ name, email });

  function edit(field: "name" | "email", value: string) {
    (field === "name" ? setName : setEmail)(value);
    if (errors[field]) setErrors((c) => ({ ...c, [field]: undefined }));
    setSent(false);
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    const found = validateAccessRequest({ name, email });
    setErrors(found);
    if (found.name || found.email) {
      (found.name ? nameRef : emailRef).current?.focus();
      return;
    }
    setSent(true);
    openMail(href);
  }

  async function copyAddress() {
    window.clearTimeout(timer.current);
    try {
      await navigator.clipboard.writeText(ACCESS_EMAIL);
      setCopy("copied");
    } catch {
      setCopy("failed");
    }
    timer.current = window.setTimeout(() => setCopy("idle"), 3000);
  }

  return (
    <form onSubmit={submit} noValidate aria-labelledby="request-title" className="flex flex-col gap-ds-md">
      <div className="flex flex-col gap-[6px]">
        <h1 id="request-title" className="text-h2 text-ink">
          Request access
        </h1>
        <p className="text-body-s text-ink-muted">
          Accounts are created by an admin. Send a request and you will get a one-time password.
        </p>
      </div>
      <Input
        ref={nameRef}
        label="Full name"
        name="name"
        autoComplete="name"
        placeholder="Sara Khan"
        helper="Shown to your team."
        error={errors.name}
        value={name}
        onChange={(e) => edit("name", e.target.value)}
      />
      <Input
        ref={emailRef}
        label="Work email"
        type="email"
        name="email"
        autoComplete="email"
        inputMode="email"
        spellCheck={false}
        autoCapitalize="none"
        placeholder="sara.khan@company.com"
        helper="We reply to this address."
        error={errors.email}
        value={email}
        onChange={(e) => edit("email", e.target.value)}
      />
      {sent ? (
        <FormNotice tone="success">
          <p>Your email app should open. An admin will create your account and send a one-time password.</p>
          <p className="mt-2 text-label-s text-ink-muted">No email app? Send the request to this address.</p>
          <div className="mt-1 flex items-center justify-between gap-2">
            <span data-testid="access-address" className="min-w-0 select-all break-all text-mono-s text-ink">
              {ACCESS_EMAIL}
            </span>
            <Button variant="secondary" icon={copy === "copied" ? "check" : "copy"} onClick={copyAddress}>
              {copy === "copied" ? "Copied" : "Copy"}
            </Button>
          </div>
          <p className="mt-1 text-label-s" aria-live="polite">
            {copy === "failed" ? <span className="text-ink-muted">Copy failed. Select the address instead.</span> : null}
            <a href={href} className="focus-ring rounded-sm text-accent no-underline hover:text-accent-hover">
              Open the email app again
            </a>
          </p>
        </FormNotice>
      ) : (
        <Button type="submit" size="L" className="w-full">
          Request access
        </Button>
      )}
      <p className="auth-switch flex flex-wrap gap-x-[6px] text-label-m">
        <span className="text-ink-muted">Already have access?</span>
        <Link
          to={AUTH_PATHS.signin}
          state={location.state}
          className="focus-ring rounded-sm text-accent no-underline hover:text-accent-hover"
        >
          Sign in
        </Link>
      </p>
    </form>
  );
}
