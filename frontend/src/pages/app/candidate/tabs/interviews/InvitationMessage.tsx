import { useState } from "react";
import { Button } from "../../../../../components/ui/Button";
import { Callout } from "../../../../../components/ui/Callout";
import { Textarea } from "../../../../../components/ui/Textarea";
import { useToast } from "../../../../../components/ui/Toast";

type Props = { message: string; link: string };

/** The invitation text for a person to send. Nothing is emailed. The link is shown once. */
export function InvitationMessage({ message, link }: Props) {
  const [copied, setCopied] = useState(false);
  const toast = useToast();

  async function copy() {
    try {
      await navigator.clipboard.writeText(message);
      setCopied(true);
      toast.show({ message: "Invitation message copied" });
    } catch {
      setCopied(false);
      toast.show({ message: "The message could not be copied. Select it and copy by hand.", tone: "danger" });
    }
  }

  return (
    <div className="flex flex-col gap-ds-sm">
      <Callout tone="info" title="Copy this message and send it to the candidate">
        Nothing is emailed. The link is shown only now; asking for the message again makes a new link.
      </Callout>
      <Textarea label="Invitation message" readOnly rows={9} value={message} onFocus={(e) => e.currentTarget.select()} />
      <div className="flex flex-wrap items-center gap-ds-sm">
        <Button variant="secondary" icon="copy" onClick={copy}>
          {copied ? "Copied" : "Copy message"}
        </Button>
        <span className="min-w-0 break-all font-mono text-mono-s text-ink-muted">{link}</span>
      </div>
    </div>
  );
}
