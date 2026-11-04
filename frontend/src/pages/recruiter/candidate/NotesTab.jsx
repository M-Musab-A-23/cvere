import { useState } from "react";
import Alert from "../../../components/Alert.jsx";
import Button from "../../../components/Button.jsx";
import { Loading } from "../../../components/Spinner.jsx";
import { api } from "../../../api.js";
import { parseServerDate } from "../../../utils/format.js";
import useLoad from "../../../utils/useLoad.js";

export const MAX_NOTE = 2000;

export function formatDateTime(value) {
  const date = parseServerDate(value);
  if (!date || Number.isNaN(date.getTime())) return "";
  return date.toLocaleString("en-GB", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
}

function Composer({ initial = "", label, submitLabel, busy, onSubmit, onCancel }) {
  const [text, setText] = useState(initial);
  const left = MAX_NOTE - text.length;
  return (
    <form
      className="note-form"
      onSubmit={(event) => {
        event.preventDefault();
        if (text.trim()) onSubmit(text.trim());
      }}
    >
      <label>
        <span className="visually-hidden">{label}</span>
        <textarea
          aria-label={label}
          rows={3}
          maxLength={MAX_NOTE}
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder={label}
        />
      </label>
      <div className="btn-row">
        <Button type="submit" small busy={busy} disabled={!text.trim()}>
          {submitLabel}
        </Button>
        {onCancel && (
          <Button variant="secondary" small onClick={onCancel}>
            Cancel
          </Button>
        )}
        <span className={`muted note-form__count ${left < 100 ? "note-form__count--low" : ""}`.trim()}>
          {left} characters left
        </span>
      </div>
    </form>
  );
}

// Notes are for the team. They are never shown to the candidate and never sent to the model.
export default function NotesTab({ applicationId, onChange }) {
  const { data: notes, error, loading, reload } = useLoad(() => api.notes(applicationId), [applicationId]);
  const [editing, setEditing] = useState(null);
  const [deleting, setDeleting] = useState(null);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState(null);

  async function run(fn) {
    setBusy(true);
    setActionError(null);
    try {
      await fn();
      reload();
      onChange?.();
      return true;
    } catch (err) {
      setActionError(err.message);
      return false;
    } finally {
      setBusy(false);
    }
  }

  if (loading && !notes) return <Loading />;
  if (error && !notes) return <Alert variant="error">{error.message}</Alert>;

  return (
    <section className="stack" aria-label="Notes">
      <p className="muted">Only your team sees these notes. They are never shown to the candidate or used for scoring.</p>
      {actionError && <Alert variant="error">{actionError}</Alert>}
      <Composer
        key={notes.length}
        label="Add a note"
        submitLabel="Add note"
        busy={busy && editing === null}
        onSubmit={(body) => run(() => api.addNote(applicationId, body))}
      />
      {notes.length === 0 && <p className="muted">No notes yet.</p>}
      <ul className="notes">
        {notes.map((note) => (
          <li key={note.id} className="note card" data-testid={`note-${note.id}`}>
            <div className="note__meta">
              <strong>{note.author_name}</strong>
              <span className="muted">
                {formatDateTime(note.created_at)}
                {note.edited_at && ` · edited ${formatDateTime(note.edited_at)}`}
              </span>
            </div>
            {editing === note.id ? (
              <Composer
                initial={note.body}
                label="Edit note"
                submitLabel="Save"
                busy={busy}
                onCancel={() => setEditing(null)}
                onSubmit={async (body) => {
                  if (await run(() => api.editNote(applicationId, note.id, body))) setEditing(null);
                }}
              />
            ) : (
              <p className="note__body">{note.body}</p>
            )}
            {editing !== note.id && (note.can_edit || note.can_delete) && (
              <div className="btn-row">
                {note.can_edit && (
                  <Button variant="secondary" small onClick={() => setEditing(note.id)}>
                    Edit
                  </Button>
                )}
                {note.can_delete &&
                  (deleting === note.id ? (
                    <>
                      <Button
                        variant="danger"
                        small
                        busy={busy}
                        onClick={async () => {
                          await run(() => api.deleteNote(applicationId, note.id));
                          setDeleting(null);
                        }}
                      >
                        Confirm delete
                      </Button>
                      <Button variant="secondary" small onClick={() => setDeleting(null)}>
                        Keep
                      </Button>
                    </>
                  ) : (
                    <Button variant="secondary" small onClick={() => setDeleting(note.id)}>
                      Delete
                    </Button>
                  ))}
              </div>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
