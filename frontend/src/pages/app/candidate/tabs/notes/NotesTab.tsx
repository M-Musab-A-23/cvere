import { useState } from "react";
import { api } from "../../../../../api.js";
import { Button } from "../../../../../components/ui/Button";
import { Callout } from "../../../../../components/ui/Callout";
import { EmptyState } from "../../../../../components/ui/EmptyState";
import { Skeleton } from "../../../../../components/ui/Skeleton";
import { useToast } from "../../../../../components/ui/Toast";
import useLoad from "../../../../../utils/useLoad.js";
import { NoteComposer } from "./NoteComposer";
import { NoteItem, type Note } from "./NoteItem";

type Props = { applicationId: string; onChange?: () => void };

/** Notes are for the team. They are never shown to the candidate and never sent to the model. The
 *  server lists the newest first, so a new note appears at the top. */
export function NotesTab({ applicationId, onChange }: Props) {
  const { data: notes, error, loading, reload, retry } = useLoad<Note[]>(() => api.notes(applicationId) as Promise<Note[]>, [applicationId]);
  const [editing, setEditing] = useState<number | null>(null);
  const [deleting, setDeleting] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const toast = useToast();

  async function run(fn: () => Promise<unknown>, done: string): Promise<boolean> {
    setBusy(true);
    setActionError(null);
    try {
      await fn();
      toast.show({ message: done });
      reload();
      onChange?.();
      return true;
    } catch (err) {
      setActionError((err as Error).message);
      return false;
    } finally {
      setBusy(false);
    }
  }

  if (loading && !notes) return <Skeleton className="h-40 w-full" />;
  if (!notes) {
    return (
      <Callout tone="danger" title="The notes could not be loaded" role="alert">
        <p className="m-0">{error?.message}</p>
        <Button className="mt-ds-xs" variant="secondary" icon="refresh" onClick={retry}>
          Try again
        </Button>
      </Callout>
    );
  }

  return (
    <section className="flex min-w-0 flex-col gap-ds-md" aria-label="Notes">
      <div className="glass-card flex flex-col gap-ds-sm p-ds-lg">
        <p className="m-0 text-body-s text-ink-muted">Only your team sees these notes. They are never shown to the candidate or used for scoring.</p>
        <NoteComposer
          label="Add a note"
          submitLabel="Add note"
          busy={busy && editing === null}
          onSubmit={(body) => run(() => api.addNote(applicationId, body), "Note added")}
        />
      </div>
      {actionError && (
        <Callout tone="danger" title="That did not work" role="alert">
          {actionError}
        </Callout>
      )}
      {notes.length === 0 ? (
        <EmptyState title="No notes yet" icon="message">
          Notes you add appear here, newest first.
        </EmptyState>
      ) : (
        <ul className="m-0 flex list-none flex-col gap-ds-sm p-0" aria-label="Notes, newest first">
          {notes.map((note) => (
            <NoteItem
              key={note.id}
              note={note}
              editing={editing === note.id}
              deleting={deleting === note.id}
              busy={busy}
              onEdit={() => setEditing(note.id)}
              onCancelEdit={() => setEditing(null)}
              onSave={async (body) => {
                const ok = await run(() => api.editNote(applicationId, note.id, body), "Note saved");
                if (ok) setEditing(null);
                return ok;
              }}
              onAskDelete={() => setDeleting(note.id)}
              onKeep={() => setDeleting(null)}
              onDelete={async () => {
                await run(() => api.deleteNote(applicationId, note.id), "Note deleted");
                setDeleting(null);
              }}
            />
          ))}
        </ul>
      )}
    </section>
  );
}
