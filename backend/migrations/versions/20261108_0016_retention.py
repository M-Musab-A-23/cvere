"""Data retention: when a job was closed, when an application's personal data was removed, the
withdrawn stage and the retention_sweep queue job.

Jobs that are already closed get the time of this migration as their closing time, so their
retention period starts now rather than at some guessed earlier date.

Revision ID: 0016
Revises: 0015
Create Date: 2026-11-08
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

STAGES = (
    "applied",
    "screened",
    "shortlisted",
    "interview_scheduled",
    "interviewed",
    "decided",
    "rejected",
    "decision_pending",
    "offered",
    "hired",
    "offer_declined",
    "on_hold",
)
KINDS = ("parse", "rubric", "verify", "assess", "rank", "interview_kit", "expire_offers")


def _set_check(table: str, name: str, column: str, values) -> None:
    with op.batch_alter_table(table) as batch:
        batch.drop_constraint(op.f(name), type_="check")
        batch.create_check_constraint(
            op.f(name), f"{column} IN (" + ", ".join(f"'{v}'" for v in values) + ")"
        )


def upgrade() -> None:
    with op.batch_alter_table("jobs") as batch:
        batch.add_column(sa.Column("closed_at", sa.DateTime(), nullable=True))
    with op.batch_alter_table("applications") as batch:
        batch.add_column(sa.Column("anonymised_at", sa.DateTime(), nullable=True))
        batch.add_column(sa.Column("anonymised_reason", sa.String(length=20), nullable=True))
    op.execute("UPDATE jobs SET closed_at = CURRENT_TIMESTAMP WHERE status = 'closed'")
    _set_check("applications", "ck_applications_applicationstage", "stage", (*STAGES, "withdrawn"))
    _set_check("queue_jobs", "ck_queue_jobs_queuekind", "kind", (*KINDS, "retention_sweep"))


def downgrade() -> None:
    op.execute("DELETE FROM queue_jobs WHERE kind = 'retention_sweep'")
    _set_check("queue_jobs", "ck_queue_jobs_queuekind", "kind", KINDS)
    # A withdrawn application has no earlier stage to go back to; it reads as rejected.
    op.execute("UPDATE applications SET stage = 'rejected' WHERE stage = 'withdrawn'")
    _set_check("applications", "ck_applications_applicationstage", "stage", STAGES)
    with op.batch_alter_table("applications") as batch:
        batch.drop_column("anonymised_reason")
        batch.drop_column("anonymised_at")
    with op.batch_alter_table("jobs") as batch:
        batch.drop_column("closed_at")
