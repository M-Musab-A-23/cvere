import { useState } from "react";
import { Button } from "../../../../../components/ui/Button";
import { Textarea } from "../../../../../components/ui/Textarea";
import { cn } from "../../../../../utils/cn";

/** The longest note the server accepts. */
export const MAX_NOTE = 2000;

type Props = {
  initial?: string;
  label: string;
  submitLabel: string;
  busy: boolean;
  /** Resolves true when the note was saved, so the composer can clear itself. */
  onSubmit: (body: string) => Promise<boolean>;
  onCancel?: () => void;
};

/** Writes or edits a note, with the characters left, since the server has a limit. */
export function NoteComposer({ initial = "", label, submitLabel, busy, onSubmit, onCancel }: Props) {
  const [text, setText] = useState(initial);
  const left = MAX_NOTE - text.length;
  return (
    <form
      className="flex flex-col gap-ds-xs"
      onSubmit={async (event) => {
        event.preventDefault();
        if (!text.trim()) return;
        if ((await onSubmit(text.trim())) && !initial) setText("");
      }}
    >
      <Textarea label={label} rows={3} maxLength={MAX_NOTE} value={text} onChange={(e) => setText(e.target.value)} />
      <div className="flex flex-wrap items-center gap-ds-xs">
        <Button type="submit" loading={busy} disabled={!text.trim()}>
          {submitLabel}
        </Button>
        {onCancel && (
          <Button variant="ghost" onClick={onCancel} disabled={busy}>
            Cancel
          </Button>
        )}
        <span aria-live="polite" className={cn("ml-auto text-label-s tabular-nums", left < 100 ? "text-status-warning" : "text-ink-muted")}>
          {left} characters left
        </span>
      </div>
    </form>
  );
}
