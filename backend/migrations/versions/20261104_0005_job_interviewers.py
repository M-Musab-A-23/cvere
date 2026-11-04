"""Assign interviewers to jobs.

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-04
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "job_interviewers",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("job_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("assigned_by", sa.String(length=200), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["job_id"], ["jobs.id"], name=op.f("fk_job_interviewers_job_id_jobs")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_job_interviewers_user_id_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_job_interviewers")),
        sa.UniqueConstraint("job_id", "user_id", name="uq_job_interviewers_job_id_user_id"),
    )
    op.create_index(
        op.f("ix_job_interviewers_job_id"), "job_interviewers", ["job_id"], unique=False
    )
    op.create_index(
        op.f("ix_job_interviewers_user_id"), "job_interviewers", ["user_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_job_interviewers_user_id"), table_name="job_interviewers")
    op.drop_index(op.f("ix_job_interviewers_job_id"), table_name="job_interviewers")
    op.drop_table("job_interviewers")
