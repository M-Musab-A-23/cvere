import { useState } from "react";
import { Button } from "../../../../../components/ui/Button";
import { Textarea } from "../../../../../components/ui/Textarea";
import { useToast } from "../../../../../components/ui/Toast";
import type { SentMessage } from "./types";

/** The offer message for a person to send. Nothing is emailed. */
export function OfferMessage({ message, link }: SentMessage) {
  const [copied, setCopied] = useState(false);
  const toast = useToast();
  async function copy() {
    try {
      await navigator.clipboard.writeText(message);
      setCopied(true);
      toast.show({ message: "Offer message copied" });
    } catch {
      setCopied(false);
      toast.show({ message: "The message could not be copied. Select it and copy by hand.", tone: "danger" });
    }
  }
  return (
    <div className="flex flex-col gap-ds-sm" role="group" aria-label="Offer message">
      <p className="m-0 text-body-s text-ink-muted">Nothing is emailed. Copy this message and send it to the candidate yourself.</p>
      <Textarea readOnly rows={8} value={message} aria-label="Message to the candidate" />
      <div className="flex flex-wrap items-center gap-ds-sm">
        <Button variant="secondary" icon="copy" onClick={copy}>
          {copied ? "Copied" : "Copy message"}
        </Button>
        <a href={link} className="focus-ring rounded-sm text-body-s text-accent underline">
          Open the candidate&apos;s status page
        </a>
      </div>
    </div>
  );
}
