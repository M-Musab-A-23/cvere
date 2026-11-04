"""Add interview slots and bookings; rename the stage "scheduled" to "interview_scheduled".

The placeholder interview_slots table from the baseline was never written to; it is replaced.

Revision ID: 0008
Revises: 0007
Create Date: 2026-11-04
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BEFORE = ("applied", "screened", "shortlisted", "scheduled", "interviewed", "decided", "rejected")
AFTER = (
    "applied",
    "screened",
    "shortlisted",
    "interview_scheduled",
    "interviewed",
    "decided",
    "rejected",
)


def _set_stages(values) -> None:
    with op.batch_alter_table("applications") as batch:
        batch.drop_constraint(op.f("ck_applications_applicationstage"), type_="check")
        batch.create_check_constraint(
            op.f("ck_applications_applicationstage"),
            "stage IN (" + ", ".join(f"'{v}'" for v in values) + ")",
        )


def _old_slots() -> None:
    op.create_table(
        "interview_slots",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("job_id", sa.Integer(), nullable=False),
        sa.Column("interviewer", sa.String(length=200), nullable=False),
        sa.Column("starts_at", sa.DateTime(), nullable=False),
        sa.Column("ends_at", sa.DateTime(), nullable=False),
        sa.Column("application_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["application_id"],
            ["applications.id"],
            name=op.f("fk_interview_slots_application_id_applications"),
        ),
        sa.ForeignKeyConstraint(
            ["job_id"], ["jobs.id"], name=op.f("fk_interview_slots_job_id_jobs")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_interview_slots")),
    )


def upgrade() -> None:
    # widen the constraint, move the rows, then narrow it
    _set_stages((*BEFORE, "interview_scheduled"))
    op.execute("UPDATE applications SET stage = 'interview_scheduled' WHERE stage = 'scheduled'")
    _set_stages(AFTER)

    op.drop_table("interview_slots")
    op.create_table(
        "interview_slots",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("stage_id", sa.Integer(), nullable=False),
        sa.Column("interviewer_id", sa.Integer(), nullable=False),
        sa.Column("starts_at", sa.DateTime(), nullable=False),
        sa.Column("ends_at", sa.DateTime(), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["interviewer_id"], ["users.id"], name=op.f("fk_interview_slots_interviewer_id_users")
        ),
        sa.ForeignKeyConstraint(
            ["stage_id"],
            ["interview_stages.id"],
            name=op.f("fk_interview_slots_stage_id_interview_stages"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_interview_slots")),
    )
    op.create_index(
        op.f("ix_interview_slots_interviewer_id"),
        "interview_slots",
        ["interviewer_id"],
        unique=False,
    )
    op.create_index(
        "ix_interview_slots_stage_id_starts_at",
        "interview_slots",
        ["stage_id", "starts_at"],
        unique=False,
    )
    op.create_table(
        "interview_bookings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("application_id", sa.Integer(), nullable=False),
        sa.Column("stage_id", sa.Integer(), nullable=False),
        sa.Column("invitation_id", sa.Integer(), nullable=False),
        sa.Column("slot_id", sa.Integer(), nullable=False),
        sa.Column("active_slot_id", sa.Integer(), nullable=True),
        sa.Column("active_key", sa.String(length=40), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "booked",
                "rescheduled",
                "cancelled",
                name="bookingstatus",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("panel_ids", sa.JSON(), nullable=False),
        sa.Column("starts_at", sa.DateTime(), nullable=False),
        sa.Column("ends_at", sa.DateTime(), nullable=False),
        sa.Column("booked_by", sa.String(length=200), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("ended_at", sa.DateTime(), nullable=True),
        sa.Column("ended_by", sa.String(length=200), nullable=True),
        sa.Column("end_reason", sa.Text(), nullable=True),
        sa.Column("replaced_by_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["active_slot_id"],
            ["interview_slots.id"],
            name=op.f("fk_interview_bookings_active_slot_id_interview_slots"),
        ),
        sa.ForeignKeyConstraint(
            ["application_id"],
            ["applications.id"],
            name=op.f("fk_interview_bookings_application_id_applications"),
        ),
        sa.ForeignKeyConstraint(
            ["invitation_id"],
            ["interview_invitations.id"],
            name=op.f("fk_interview_bookings_invitation_id_interview_invitations"),
        ),
        sa.ForeignKeyConstraint(
            ["slot_id"],
            ["interview_slots.id"],
            name=op.f("fk_interview_bookings_slot_id_interview_slots"),
        ),
        sa.ForeignKeyConstraint(
            ["stage_id"],
            ["interview_stages.id"],
            name=op.f("fk_interview_bookings_stage_id_interview_stages"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_interview_bookings")),
        sa.UniqueConstraint("active_key", name=op.f("uq_interview_bookings_active_key")),
        sa.UniqueConstraint("active_slot_id", name=op.f("uq_interview_bookings_active_slot_id")),
    )
    for column in ("application_id", "slot_id", "stage_id"):
        op.create_index(
            op.f(f"ix_interview_bookings_{column}"),
            "interview_bookings",
            [column],
            unique=False,
        )


def downgrade() -> None:
    for column in ("stage_id", "slot_id", "application_id"):
        op.drop_index(op.f(f"ix_interview_bookings_{column}"), table_name="interview_bookings")
    op.drop_table("interview_bookings")
    op.drop_index("ix_interview_slots_stage_id_starts_at", table_name="interview_slots")
    op.drop_index(op.f("ix_interview_slots_interviewer_id"), table_name="interview_slots")
    op.drop_table("interview_slots")
    _old_slots()
    _set_stages((*BEFORE, "interview_scheduled"))
    op.execute("UPDATE applications SET stage = 'scheduled' WHERE stage = 'interview_scheduled'")
    _set_stages(BEFORE)
