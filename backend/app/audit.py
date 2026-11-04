"""Audit entries: who did what. Every recruiter action is written through `record`."""

from dataclasses import dataclass

from sqlalchemy.orm import Session

from .models import AuditLog, User


@dataclass(frozen=True)
class Actor:
    """Who acted. `name` is shown in the timeline; the id and email identify a logged-in user."""

    name: str
    user_id: int | None = None
    email: str | None = None

    @classmethod
    def of(cls, user: User) -> "Actor":
        return cls(user.full_name, user.id, user.email)

    def to_payload(self) -> dict:
        return {"name": self.name, "user_id": self.user_id, "email": self.email}


SYSTEM = Actor("system")
CANDIDATE = Actor("candidate")


def as_actor(value: "Actor | User | dict | str | None") -> Actor:
    """Accepts an Actor, a User, the dict a queued job carries, or a plain name."""
    if value is None:
        return SYSTEM
    if isinstance(value, Actor):
        return value
    if isinstance(value, User):
        return Actor.of(value)
    if isinstance(value, dict):
        return Actor(value.get("name") or "system", value.get("user_id"), value.get("email"))
    return Actor(str(value))


def record(
    db: Session,
    actor: "Actor | User | dict | str | None",
    action: str,
    entity_type: str,
    entity_id: int | None = None,
    detail: dict | None = None,
    **extra,
) -> AuditLog:
    """Add an audit entry to the session. The caller commits."""
    who = as_actor(actor)
    entry = AuditLog(
        actor=who.name,
        actor_user_id=who.user_id,
        actor_email=who.email,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        detail={**(detail or {}), **extra},
    )
    db.add(entry)
    return entry
