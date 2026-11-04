"""Recruiter notes on an application. Visible to the team, never to the candidate, and never read
by anything that builds a prompt for the model."""

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import auth
from ..access import visible_application
from ..audit import record
from ..db import get_db
from ..models import Note, NoteVisibility, User

router = APIRouter(
    prefix="/api/applications/{application_id}/notes",
    tags=["notes"],
    dependencies=[Depends(auth.anyone)],
)

MAX_NOTE_LENGTH = 2000


class NoteBody(BaseModel):
    body: str = Field(max_length=MAX_NOTE_LENGTH)

    @field_validator("body")
    @classmethod
    def _not_empty(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("A note cannot be empty")
        return value


class NoteOut(BaseModel):
    id: int
    application_id: int
    author_id: int
    author_name: str
    body: str
    visibility: str
    created_at: datetime
    edited_at: datetime | None
    can_edit: bool
    can_delete: bool


def _out(note: Note, user: User) -> NoteOut:
    own = note.author_id == user.id
    return NoteOut(
        id=note.id,
        application_id=note.application_id,
        author_id=note.author_id,
        author_name=note.author.full_name,
        body=note.body,
        visibility=note.visibility.value,
        created_at=note.created_at,
        edited_at=note.edited_at,
        can_edit=own,
        can_delete=own or user.role.value == "admin",
    )


def _get_note(db: Session, application_id: int, note_id: int) -> Note:
    note = db.get(Note, note_id)
    if note is None or note.application_id != application_id:
        raise HTTPException(status_code=404, detail="Note not found")
    return note


@router.get("", response_model=list[NoteOut])
def list_notes(
    application_id: int, user: User = Depends(auth.anyone), db: Session = Depends(get_db)
):
    visible_application(db, user, application_id)
    notes = db.scalars(
        select(Note).where(Note.application_id == application_id).order_by(Note.id.desc())
    ).all()
    return [_out(n, user) for n in notes]


@router.post("", response_model=NoteOut, status_code=201)
def add_note(
    application_id: int,
    body: NoteBody,
    user: User = Depends(auth.anyone),
    db: Session = Depends(get_db),
):
    visible_application(db, user, application_id)
    note = Note(
        application_id=application_id,
        author_id=user.id,
        body=body.body,
        visibility=NoteVisibility.team,
        created_at=auth.now(),
    )
    db.add(note)
    db.flush()
    record(db, user, "note_added", "application", application_id, {"note_id": note.id})
    db.commit()
    db.refresh(note)
    return _out(note, user)


@router.patch("/{note_id}", response_model=NoteOut)
def edit_note(
    application_id: int,
    note_id: int,
    body: NoteBody,
    user: User = Depends(auth.anyone),
    db: Session = Depends(get_db),
):
    visible_application(db, user, application_id)
    note = _get_note(db, application_id, note_id)
    if note.author_id != user.id:
        raise HTTPException(status_code=403, detail="You can only edit your own notes")
    note.body = body.body
    note.edited_at = auth.now()
    record(db, user, "note_edited", "application", application_id, {"note_id": note.id})
    db.commit()
    db.refresh(note)
    return _out(note, user)


@router.delete("/{note_id}", status_code=204)
def delete_note(
    application_id: int,
    note_id: int,
    user: User = Depends(auth.anyone),
    db: Session = Depends(get_db),
):
    visible_application(db, user, application_id)
    note = _get_note(db, application_id, note_id)
    if note.author_id != user.id and user.role.value != "admin":
        raise HTTPException(status_code=403, detail="You can only delete your own notes")
    record(
        db,
        user,
        "note_deleted",
        "application",
        application_id,
        {"note_id": note.id, "author_id": note.author_id},
    )
    db.delete(note)
    db.commit()
