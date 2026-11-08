import { useState } from "react";
import { useLocation } from "react-router-dom";
import { Container } from "../../components/Container";
import { Button, ButtonLink, Callout, Icon } from "../../components/ui";

type SubmittedState = { token?: string; reference?: string; jobTitle?: string } | null;

export default function Submitted() {
  const state = useLocation().state as SubmittedState;
  const [copied, setCopied] = useState(false);

  if (!state?.token) {
    return (
      <Container className="flex max-w-[640px] flex-col gap-5 pb-8 pt-16">
        <h1 className="text-h1 text-ink">Application received</h1>
        <p className="text-body-m text-ink-muted">
          Your status link is shown only once, right after you apply. If you have saved it, open it to check your
          status.
        </p>
        <div>
          <ButtonLink to="/careers" variant="secondary">
            Back to open positions
          </ButtonLink>
        </div>
      </Container>
    );
  }

  const path = `/status/${state.token}`;
  const url = `${window.location.origin}${path}`;

  async function copy() {
    try {
      await navigator.clipboard.writeText(url);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  }

  return (
    <Container className="flex max-w-[680px] flex-col gap-6 pb-8 pt-16">
      <div className="flex flex-col gap-4">
        <span className="flex h-12 w-12 items-center justify-center rounded-full bg-[#4ade9b] text-[#0b1324]">
          <Icon name="check" size={24} strokeWidth={3} />
        </span>
        <h1 className="text-h1 text-ink">Application received</h1>
        <p className="text-body-m text-ink-muted">
          Thank you{state.jobTitle ? ` for applying to ${state.jobTitle}` : ""}. Your reference is{" "}
          <strong className="font-mono text-ink">{state.reference}</strong>.
        </p>
      </div>
      <Callout tone="warning" title="Save your status link now">
        This link is the only way to check where your application stands. We cannot look it up or send it again, so
        copy it somewhere safe.
      </Callout>
      <div className="glass-card flex flex-col gap-4 !rounded-[28px] p-6">
        <div className="flex flex-wrap items-center gap-3">
          <code data-testid="status-link" className="min-w-0 flex-1 break-all font-mono text-mono-s text-ink">
            {url}
          </code>
          <Button variant="secondary" onClick={copy} icon={copied ? "check" : undefined}>
            {copied ? "Copied" : "Copy link"}
          </Button>
        </div>
        <span className="sr-only" role="status">
          {copied ? "Link copied to clipboard" : ""}
        </span>
        <div>
          <ButtonLink to={path} variant="ghost">
            Open your status page
          </ButtonLink>
        </div>
      </div>
    </Container>
  );
}
