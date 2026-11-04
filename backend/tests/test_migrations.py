"""The Alembic migrations build exactly the schema the models describe."""

import pytest
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from backend.app.db import Base
from backend.app.migrate import alembic_config, check_schema_current, upgrade_to_head
from backend.app.models import ApplicationStage, enum_column

JOB = (
    "INSERT INTO jobs (title, description, employment_type, status) "
    "VALUES ('t', 'd', 'full_time', '{status}')"
)


@pytest.fixture
def fresh(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'fresh.db'}")
    yield engine
    engine.dispose()


def test_upgrade_to_head_creates_every_table_and_leaves_no_model_change_pending(fresh):
    upgrade_to_head(fresh)
    tables = set(inspect(fresh).get_table_names())
    assert {t.name for t in Base.metadata.sorted_tables} <= tables
    with fresh.connect() as connection:
        context = MigrationContext.configure(connection, opts={"compare_type": True})
        assert compare_metadata(context, Base.metadata) == []


def test_the_server_refuses_to_start_on_an_empty_or_old_schema(fresh):
    with pytest.raises(RuntimeError, match="alembic upgrade head"):
        check_schema_current(fresh)
    upgrade_to_head(fresh)
    check_schema_current(fresh)


def test_migrations_can_be_run_again_and_rolled_back(fresh):
    from alembic import command

    upgrade_to_head(fresh)
    upgrade_to_head(fresh)  # nothing to do the second time
    config = alembic_config()
    with fresh.begin() as connection:
        config.attributes["connection"] = connection
        command.downgrade(config, "base")
    assert "jobs" not in inspect(fresh).get_table_names()


def test_enums_are_strings_with_a_check_constraint_not_native_enums(fresh):
    upgrade_to_head(fresh)
    with fresh.begin() as connection:
        connection.execute(text(JOB.format(status="open")))
        with pytest.raises(IntegrityError):
            connection.execute(text(JOB.format(status="bogus")))
    column = next(c for c in inspect(fresh).get_columns("applications") if c["name"] == "stage")
    assert column["type"].__class__.__name__ == "VARCHAR"


def test_the_rejected_stage_is_allowed_by_the_constraint(fresh):
    upgrade_to_head(fresh)
    with fresh.begin() as connection:
        connection.execute(
            text("INSERT INTO candidates (name, email) VALUES ('c', 'c@example.com')")
        )
        connection.execute(text(JOB.format(status="open")))
        connection.execute(
            text(
                "INSERT INTO applications (job_id, candidate_id, cv_path, consent_given, "
                "form_links, stage) VALUES (1, 1, 'x.pdf', 1, '[]', :stage)"
            ),
            {"stage": ApplicationStage.rejected.value},
        )


def test_every_enum_column_is_non_native_with_room_for_longer_values():
    from sqlalchemy import Enum

    enums = [
        column.type
        for table in Base.metadata.sorted_tables
        for column in table.columns
        if isinstance(column.type, Enum)
    ]
    assert enums, "no enum columns found"
    assert all(e.native_enum is False and e.create_constraint and e.length == 32 for e in enums)
    assert enum_column(ApplicationStage).native_enum is False


def test_the_check_constraints_allow_every_value_of_the_models_enums(fresh):
    """A value added to a Python enum must also be added to its constraint by a migration."""
    from sqlalchemy import Enum

    upgrade_to_head(fresh)
    found = inspect(fresh)
    for table in Base.metadata.sorted_tables:
        checks = " ".join(c["sqltext"] for c in found.get_check_constraints(table.name))
        for column in table.columns:
            if isinstance(column.type, Enum):
                for value in column.type.enums:
                    assert f"'{value}'" in checks, (table.name, column.name, value)
