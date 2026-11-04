"""Add the interview plan: stages and their interviewers.

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-04
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "interview_stages",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("job_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("duration_minutes", sa.Integer(), nullable=False),
        sa.Column("dimension_keys", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["job_id"], ["jobs.id"], name=op.f("fk_interview_stages_job_id_jobs")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_interview_stages")),
    )
    op.create_index(
        op.f("ix_interview_stages_job_id"), "interview_stages", ["job_id"], unique=False
    )
    op.create_table(
        "interview_stage_interviewers",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("stage_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["stage_id"],
            ["interview_stages.id"],
            name=op.f("fk_interview_stage_interviewers_stage_id_interview_stages"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_interview_stage_interviewers_user_id_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_interview_stage_interviewers")),
        sa.UniqueConstraint(
            "stage_id", "user_id", name="uq_interview_stage_interviewers_stage_id_user_id"
        ),
    )
    op.create_index(
        op.f("ix_interview_stage_interviewers_stage_id"),
        "interview_stage_interviewers",
        ["stage_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_interview_stage_interviewers_user_id"),
        "interview_stage_interviewers",
        ["user_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_interview_stage_interviewers_user_id"), table_name="interview_stage_interviewers"
    )
    op.drop_index(
        op.f("ix_interview_stage_interviewers_stage_id"), table_name="interview_stage_interviewers"
    )
    op.drop_table("interview_stage_interviewers")
    op.drop_index(op.f("ix_interview_stages_job_id"), table_name="interview_stages")
    op.drop_table("interview_stages")
