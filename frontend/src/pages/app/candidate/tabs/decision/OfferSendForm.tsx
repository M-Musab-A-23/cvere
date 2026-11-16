import { useState } from "react";
import { api } from "../../../../../api.js";
import { Button } from "../../../../../components/ui/Button";
import { Callout } from "../../../../../components/ui/Callout";
import { Input } from "../../../../../components/ui/Input";
import { Textarea } from "../../../../../components/ui/Textarea";
import type { OfferData, OfferDetails, Offer, SentMessage } from "./types";

type Props = {
  applicationId: string;
  defaults: OfferData["defaults"];
  onSent: (result: SentMessage & { offer: Offer; message: string }) => void;
};

/** The details of an approved offer. The letter must be previewed before it can be sent. */
export function OfferSendForm({ applicationId, defaults, onSent }: Props) {
  const [form, setForm] = useState({
    start_date: "",
    employment_type: (defaults.employment_type ?? "").replace("_", " "),
    location: defaults.location ?? "",
    compensation_text: "",
    response_days: String(defaults.response_days ?? 7),
  });
  const [busy, setBusy] = useState<"preview" | "send" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const set = (key: keyof typeof form) => (e: { target: { value: string } }) => setForm((f) => ({ ...f, [key]: e.target.value }));
  const details = (): OfferDetails => ({ ...form, response_days: Number(form.response_days) });

  async function showPreview() {
    setBusy("preview");
    setError(null);
    try {
      setPreview((await api.previewOffer(applicationId, details())) as string);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(null);
    }
  }
  async function send() {
    setBusy("send");
    setError(null);
    try {
      onSent((await api.sendOffer(applicationId, details())) as SentMessage & { offer: Offer; message: string });
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(null);
    }
  }

  return (
    <form className="flex flex-col gap-ds-sm" onSubmit={(e) => e.preventDefault()} aria-label="Offer details">
      <div className="grid gap-ds-sm md:grid-cols-2">
        <Input label="Start date" type="date" required value={form.start_date} onChange={set("start_date")} />
        <Input label="Employment type" value={form.employment_type} onChange={set("employment_type")} />
        <Input label="Location (optional)" value={form.location} onChange={set("location")} />
        <Input label="Days to respond" type="number" min={1} max={60} value={form.response_days} onChange={set("response_days")} />
      </div>
      <Textarea
        label="Compensation (optional)"
        rows={2}
        value={form.compensation_text}
        onChange={set("compensation_text")}
        helper="Free text, printed in the letter as written."
      />
      {error && (
        <Callout tone="danger" title="That did not work" role="alert">
          {error}
        </Callout>
      )}
      <div className="flex flex-wrap items-center gap-ds-xs">
        <Button variant="secondary" loading={busy === "preview"} disabled={!form.start_date} onClick={showPreview}>
          Preview the letter
        </Button>
        <Button loading={busy === "send"} disabled={!form.start_date || !preview} onClick={send}>
          Send the offer
        </Button>
        {!preview && <span className="text-label-s text-ink-muted">Preview the letter before you send it.</span>}
      </div>
      {preview && (
        <iframe title="Offer letter preview" src={preview} className="h-[560px] w-full rounded-lg border border-line-subtle bg-white" />
      )}
    </form>
  );
}
