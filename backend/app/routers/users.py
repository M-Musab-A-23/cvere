"""User administration. Admins only."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import auth
from ..audit import record
from ..db import get_db
from ..models import User, UserRole
from ..schemas import UserOut

router = APIRouter(prefix="/api/users", tags=["users"], dependencies=[Depends(auth.admin_only)])


class UserCreate(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    full_name: str = Field(min_length=1, max_length=200)
    role: UserRole


class RoleBody(BaseModel):
    role: UserRole


class UserWithPassword(UserOut):
    """Returned once, when a password is generated. It is not stored in a readable form."""

    one_time_password: str


def _get_user(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    return user


def _other_active_admins(db: Session, user: User) -> int:
    return db.scalar(
        select(func.count()).where(
            User.role == UserRole.admin, User.is_active.is_(True), User.id != user.id
        )
    )


def _with_password(user: User, password: str) -> dict:
    return {**UserOut.model_validate(user).model_dump(), "one_time_password": password}


@router.get("", response_model=list[UserOut])
def list_users(db: Session = Depends(get_db)):
    return db.scalars(select(User).order_by(User.full_name, User.id)).all()


@router.post("", response_model=UserWithPassword, status_code=201)
def create_user(
    body: UserCreate, admin: User = Depends(auth.admin_only), db: Session = Depends(get_db)
):
    """Create a user with a generated password, shown once. It must be changed at the first
    login."""
    email = body.email.strip().lower()
    if "@" not in email or " " in email:
        raise HTTPException(status_code=422, detail="That does not look like an email address")
    if db.scalar(select(User).where(User.email == email)) is not None:
        raise HTTPException(status_code=409, detail=f"A user with the email {email} exists")
    password = auth.generate_password()
    user = User(
        email=email,
        full_name=body.full_name.strip(),
        role=body.role,
        password_hash=auth.hash_password(password),
        is_active=True,
        must_change_password=True,
    )
    db.add(user)
    db.flush()
    record(db, admin, "user_created", "user", user.id, {"email": email, "role": body.role.value})
    db.commit()
    db.refresh(user)
    return _with_password(user, password)


@router.post("/{user_id}/reset-password", response_model=UserWithPassword)
def reset_password(
    user_id: int, admin: User = Depends(auth.admin_only), db: Session = Depends(get_db)
):
    """A new one-time password, shown once. The user's sessions end and the password must be
    changed at the next login."""
    user = _get_user(db, user_id)
    password = auth.generate_password()
    user.password_hash = auth.hash_password(password)
    user.must_change_password = True
    auth.delete_sessions(db, user.id)
    record(db, admin, "password_reset", "user", user.id, {"email": user.email})
    db.commit()
    db.refresh(user)
    return _with_password(user, password)


@router.post("/{user_id}/deactivate", response_model=UserOut)
def deactivate_user(
    user_id: int, admin: User = Depends(auth.admin_only), db: Session = Depends(get_db)
):
    user = _get_user(db, user_id)
    if user.id == admin.id:
        raise HTTPException(status_code=409, detail="You cannot deactivate yourself")
    if not user.is_active:
        raise HTTPException(status_code=409, detail="This user is already deactivated")
    user.is_active = False
    ended = auth.delete_sessions(db, user.id)  # logged-in browsers stop working at once
    record(
        db,
        admin,
        "user_deactivated",
        "user",
        user.id,
        {"email": user.email, "sessions_ended": ended},
    )
    db.commit()
    db.refresh(user)
    return user


@router.post("/{user_id}/reactivate", response_model=UserOut)
def reactivate_user(
    user_id: int, admin: User = Depends(auth.admin_only), db: Session = Depends(get_db)
):
    user = _get_user(db, user_id)
    if user.is_active:
        raise HTTPException(status_code=409, detail="This user is already active")
    user.is_active = True
    record(db, admin, "user_reactivated", "user", user.id, {"email": user.email})
    db.commit()
    db.refresh(user)
    return user


@router.put("/{user_id}/role", response_model=UserOut)
def change_role(
    user_id: int,
    body: RoleBody,
    admin: User = Depends(auth.admin_only),
    db: Session = Depends(get_db),
):
    user = _get_user(db, user_id)
    if user.role == body.role:
        raise HTTPException(status_code=409, detail=f"This user is already {body.role.value}")
    if user.role == UserRole.admin and user.is_active and not _other_active_admins(db, user):
        raise HTTPException(status_code=409, detail="There must be at least one active admin")
    before = user.role
    user.role = body.role
    record(
        db,
        admin,
        "role_changed",
        "user",
        user.id,
        {"email": user.email, "from": before.value, "to": body.role.value},
    )
    db.commit()
    db.refresh(user)
    return user
