"""Add offers and the expire_offers queue job.

Revision ID: 0012
Revises: 0011
Create Date: 2026-11-06
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

KINDS = ("parse", "rubric", "verify", "assess", "rank", "interview_kit")


def _set_kinds(values) -> None:
    with op.batch_alter_table("queue_jobs") as batch:
        batch.drop_constraint(op.f("ck_queue_jobs_queuekind"), type_="check")
        batch.create_check_constraint(
            op.f("ck_queue_jobs_queuekind"),
            "kind IN (" + ", ".join(f"'{v}'" for v in values) + ")",
        )


def upgrade() -> None:
    op.create_table(
        "offers",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("application_id", sa.Integer(), nullable=False),
        sa.Column("decision_id", sa.Integer(), nullable=False),
        sa.Column("job_title", sa.String(length=200), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("employment_type", sa.String(length=100), nullable=False),
        sa.Column("location", sa.String(length=200), nullable=True),
        sa.Column("compensation_text", sa.Text(), nullable=True),
        sa.Column("response_deadline", sa.DateTime(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "sent",
                "accepted",
                "declined",
                "withdrawn",
                "expired",
                name="offerstatus",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("letter_text", sa.Text(), nullable=False),
        sa.Column("letter_path", sa.String(length=500), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=True),
        sa.Column("created_by", sa.String(length=200), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("responded_at", sa.DateTime(), nullable=True),
        sa.Column("decline_reason", sa.String(length=100), nullable=True),
        sa.Column("withdrawn_by", sa.String(length=200), nullable=True),
        sa.Column("withdrawn_at", sa.DateTime(), nullable=True),
        sa.Column("withdraw_reason", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["application_id"],
            ["applications.id"],
            name=op.f("fk_offers_application_id_applications"),
        ),
        sa.ForeignKeyConstraint(
            ["decision_id"], ["decisions.id"], name=op.f("fk_offers_decision_id_decisions")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_offers")),
        sa.UniqueConstraint("decision_id", name=op.f("uq_offers_decision_id")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_offers_token_hash")),
    )
    op.create_index(op.f("ix_offers_application_id"), "offers", ["application_id"])
    _set_kinds((*KINDS, "expire_offers"))


def downgrade() -> None:
    op.execute("DELETE FROM queue_jobs WHERE kind = 'expire_offers'")
    _set_kinds(KINDS)
    op.drop_index(op.f("ix_offers_application_id"), table_name="offers")
    op.drop_table("offers")
