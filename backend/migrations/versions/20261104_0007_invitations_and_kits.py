"""Add interview invitations, interview kits and the interview_kit queue job.

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-04
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

KINDS = ("parse", "rubric", "verify", "assess", "rank")


def _kinds(values) -> str:
    return "kind IN (" + ", ".join(f"'{v}'" for v in values) + ")"


def _set_kinds(values) -> None:
    with op.batch_alter_table("queue_jobs") as batch:
        batch.drop_constraint(op.f("ck_queue_jobs_queuekind"), type_="check")
        batch.create_check_constraint(op.f("ck_queue_jobs_queuekind"), _kinds(values))


def upgrade() -> None:
    op.create_table(
        "interview_invitations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("application_id", sa.Integer(), nullable=False),
        sa.Column("stage_id", sa.Integer(), nullable=False),
        sa.Column("invited_by", sa.String(length=200), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=True),
        sa.Column("candidate_reschedules", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["application_id"],
            ["applications.id"],
            name=op.f("fk_interview_invitations_application_id_applications"),
        ),
        sa.ForeignKeyConstraint(
            ["stage_id"],
            ["interview_stages.id"],
            name=op.f("fk_interview_invitations_stage_id_interview_stages"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_interview_invitations")),
        sa.UniqueConstraint(
            "application_id",
            "stage_id",
            name="uq_interview_invitations_application_id_stage_id",
        ),
        sa.UniqueConstraint("token_hash", name=op.f("uq_interview_invitations_token_hash")),
    )
    op.create_index(
        op.f("ix_interview_invitations_application_id"),
        "interview_invitations",
        ["application_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_interview_invitations_stage_id"),
        "interview_invitations",
        ["stage_id"],
        unique=False,
    )
    op.create_table(
        "interview_kits",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("application_id", sa.Integer(), nullable=False),
        sa.Column("stage_id", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "generating",
                "ready",
                "failed",
                name="kitstatus",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("source", sa.String(length=20), nullable=True),
        sa.Column("dimensions", sa.JSON(), nullable=False),
        sa.Column("notes", sa.JSON(), nullable=False),
        sa.Column("dropped", sa.JSON(), nullable=False),
        sa.Column("model", sa.String(length=200), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("seconds", sa.Float(), nullable=True),
        sa.Column("created_by", sa.String(length=200), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(
            ["application_id"],
            ["applications.id"],
            name=op.f("fk_interview_kits_application_id_applications"),
        ),
        sa.ForeignKeyConstraint(
            ["stage_id"],
            ["interview_stages.id"],
            name=op.f("fk_interview_kits_stage_id_interview_stages"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_interview_kits")),
        sa.UniqueConstraint(
            "application_id",
            "stage_id",
            "version",
            name="uq_interview_kits_application_id_stage_id_version",
        ),
    )
    op.create_index(
        op.f("ix_interview_kits_application_id"),
        "interview_kits",
        ["application_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_interview_kits_stage_id"), "interview_kits", ["stage_id"], unique=False
    )
    _set_kinds((*KINDS, "interview_kit"))


def downgrade() -> None:
    op.execute("DELETE FROM queue_jobs WHERE kind = 'interview_kit'")
    _set_kinds(KINDS)
    op.drop_index(op.f("ix_interview_kits_stage_id"), table_name="interview_kits")
    op.drop_index(op.f("ix_interview_kits_application_id"), table_name="interview_kits")
    op.drop_table("interview_kits")
    op.drop_index(op.f("ix_interview_invitations_stage_id"), table_name="interview_invitations")
    op.drop_index(
        op.f("ix_interview_invitations_application_id"), table_name="interview_invitations"
    )
    op.drop_table("interview_invitations")
