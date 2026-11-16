import { Button } from "../../../../../components/ui/Button";
import { exactTime, relativeTime } from "../../../../../utils/relativeTime";
import { NoteComposer } from "./NoteComposer";

export type Note = {
  id: number;
  author_name: string;
  body: string;
  created_at: string;
  edited_at: string | null;
  can_edit: boolean;
  can_delete: boolean;
};

type Props = {
  note: Note;
  editing: boolean;
  deleting: boolean;
  busy: boolean;
  onEdit: () => void;
  onCancelEdit: () => void;
  onSave: (body: string) => Promise<boolean>;
  onAskDelete: () => void;
  onKeep: () => void;
  onDelete: () => void;
};

function When({ value, prefix = "" }: { value: string; prefix?: string }) {
  return (
    <time dateTime={value} title={exactTime(value)}>
      {prefix}
      {relativeTime(value)}
    </time>
  );
}

/** One note: the author, when it was written (the exact time on hover), the text with its line
 *  breaks, and edit and delete for those allowed. */
export function NoteItem({ note, editing, deleting, busy, onEdit, onCancelEdit, onSave, onAskDelete, onKeep, onDelete }: Props) {
  return (
    <li className="glass-card flex flex-col gap-ds-xs p-ds-md" data-testid={`note-${note.id}`}>
      <p className="m-0 flex flex-wrap items-baseline gap-x-2 text-label-s text-ink-muted">
        <strong className="text-label-m text-ink">{note.author_name}</strong>
        <When value={note.created_at} />
        {note.edited_at && <When value={note.edited_at} prefix="edited " />}
      </p>
      {editing ? (
        <NoteComposer initial={note.body} label="Edit note" submitLabel="Save" busy={busy} onCancel={onCancelEdit} onSubmit={onSave} />
      ) : (
        <p className="m-0 whitespace-pre-line break-words text-body-s text-ink">{note.body}</p>
      )}
      {!editing && (note.can_edit || note.can_delete) && (
        <div className="flex flex-wrap gap-ds-xs">
          {note.can_edit && (
            <Button variant="ghost" onClick={onEdit}>
              Edit
            </Button>
          )}
          {note.can_delete &&
            (deleting ? (
              <>
                <Button variant="danger" loading={busy} onClick={onDelete}>
                  Confirm delete
                </Button>
                <Button variant="ghost" onClick={onKeep}>
                  Keep
                </Button>
              </>
            ) : (
              <Button variant="ghost" onClick={onAskDelete}>
                Delete
              </Button>
            ))}
        </div>
      )}
    </li>
  );
}
