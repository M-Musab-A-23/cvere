"""Replace the placeholder scorecards table with interview scorecards.

The baseline's scorecards table was never written to.

Revision ID: 0009
Revises: 0008
Create Date: 2026-11-04
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_table("scorecards")
    op.create_table(
        "scorecards",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("booking_id", sa.Integer(), nullable=False),
        sa.Column("application_id", sa.Integer(), nullable=False),
        sa.Column("stage_id", sa.Integer(), nullable=False),
        sa.Column("interviewer_id", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "draft",
                "submitted",
                name="scorecardstatus",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("ratings", sa.JSON(), nullable=False),
        sa.Column("recommendation", sa.String(length=20), nullable=True),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("kit_id", sa.Integer(), nullable=True),
        sa.Column("kit_version", sa.Integer(), nullable=True),
        sa.Column("lint_warnings", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("submitted_at", sa.DateTime(), nullable=True),
        sa.Column("unlocked_at", sa.DateTime(), nullable=True),
        sa.Column("unlocked_by", sa.String(length=200), nullable=True),
        sa.Column("unlock_reason", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["application_id"],
            ["applications.id"],
            name=op.f("fk_scorecards_application_id_applications"),
        ),
        sa.ForeignKeyConstraint(
            ["booking_id"],
            ["interview_bookings.id"],
            name=op.f("fk_scorecards_booking_id_interview_bookings"),
        ),
        sa.ForeignKeyConstraint(
            ["interviewer_id"], ["users.id"], name=op.f("fk_scorecards_interviewer_id_users")
        ),
        sa.ForeignKeyConstraint(
            ["kit_id"], ["interview_kits.id"], name=op.f("fk_scorecards_kit_id_interview_kits")
        ),
        sa.ForeignKeyConstraint(
            ["stage_id"],
            ["interview_stages.id"],
            name=op.f("fk_scorecards_stage_id_interview_stages"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_scorecards")),
        sa.UniqueConstraint(
            "booking_id", "interviewer_id", name="uq_scorecards_booking_id_interviewer_id"
        ),
    )
    for column in ("application_id", "booking_id", "interviewer_id"):
        op.create_index(op.f(f"ix_scorecards_{column}"), "scorecards", [column], unique=False)


def downgrade() -> None:
    for column in ("interviewer_id", "booking_id", "application_id"):
        op.drop_index(op.f(f"ix_scorecards_{column}"), table_name="scorecards")
    op.drop_table("scorecards")
    op.create_table(
        "scorecards",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("application_id", sa.Integer(), nullable=False),
        sa.Column("interviewer", sa.String(length=200), nullable=False),
        sa.Column("overall", sa.Float(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("claim_verdicts", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["application_id"],
            ["applications.id"],
            name=op.f("fk_scorecards_application_id_applications"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_scorecards")),
    )
