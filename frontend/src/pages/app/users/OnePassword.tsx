import { useState } from "react";
import { Button } from "../../../components/ui/Button";
import { Callout } from "../../../components/ui/Callout";
import { useToast } from "../../../components/ui/Toast";

export type Secret = { full_name: string; email: string; one_time_password: string };

/** A new or reset password, shown once. It is not stored anywhere the page can read again, so the
 *  admin copies it now and passes it on privately. */
export function OnePassword({ secret, onDone }: { secret: Secret; onDone: () => void }) {
  const [copied, setCopied] = useState(false);
  const toast = useToast();

  async function copy() {
    try {
      await navigator.clipboard.writeText(secret.one_time_password);
      setCopied(true);
      toast.show({ message: "Password copied" });
    } catch {
      toast.show({ message: "The password could not be copied. Select it and copy by hand.", tone: "danger" });
    }
  }

  return (
    <Callout tone="warning" title={`One-time password for ${secret.full_name}`} role="status">
      <p className="m-0">
        This is the only time it is shown; it will not be shown again. Give it to {secret.email} in person or over a private channel.
        They must change it when they first sign in.
      </p>
      <p className="m-0 mt-ds-xs">
        <code data-testid="one-time-password" className="select-all rounded-md bg-overlay px-2 py-1 font-mono text-mono-s text-ink">
          {secret.one_time_password}
        </code>
      </p>
      <div className="mt-ds-xs flex flex-wrap gap-ds-xs">
        <Button variant="secondary" icon="copy" onClick={copy}>
          {copied ? "Copied" : "Copy password"}
        </Button>
        <Button variant="ghost" onClick={onDone}>
          I have copied it
        </Button>
      </div>
    </Callout>
  );
}
