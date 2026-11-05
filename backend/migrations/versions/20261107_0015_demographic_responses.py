"""Add the voluntary demographic responses for fairness monitoring.

Revision ID: 0015
Revises: 0014
Create Date: 2026-11-07
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _enum(name: str, *values: str) -> sa.Enum:
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=True, length=32)


def upgrade() -> None:
    op.create_table(
        "demographic_responses",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("application_id", sa.Integer(), nullable=False),
        sa.Column(
            "gender",
            _enum("gender", "woman", "man", "non_binary", "self_describe", "prefer_not"),
            nullable=False,
        ),
        sa.Column(
            "age_band",
            _enum("ageband", "under_25", "25_34", "35_44", "45_plus", "prefer_not"),
            nullable=False,
        ),
        sa.Column(
            "disability", _enum("disabilityanswer", "yes", "no", "prefer_not"), nullable=False
        ),
        sa.Column(
            "first_generation_graduate",
            _enum("firstgenerationanswer", "yes", "no", "prefer_not"),
            nullable=False,
        ),
        sa.Column("submitted_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["application_id"],
            ["applications.id"],
            name=op.f("fk_demographic_responses_application_id_applications"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_demographic_responses")),
        sa.UniqueConstraint("application_id", name=op.f("uq_demographic_responses_application_id")),
    )


def downgrade() -> None:
    op.drop_table("demographic_responses")
