import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine, inspect, text

from backend.app.config import Settings
from backend.app.db import add_missing_columns
from backend.app.models import Base


def test_columns_added_in_later_milestones_are_added_to_an_old_table(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE assessments DROP COLUMN fit_adjusted"))
        conn.execute(text("ALTER TABLE assessments DROP COLUMN mode"))
    assert add_missing_columns(engine) == ["assessments.mode", "assessments.fit_adjusted"]
    names = {c["name"] for c in inspect(engine).get_columns("assessments")}
    assert {"mode", "fit_adjusted"} <= names
    assert add_missing_columns(engine) == []  # nothing left to add


def test_assessment_mode_setting_defaults_to_hybrid_and_rejects_unknown_values(monkeypatch):
    monkeypatch.delenv("ASSESSMENT_MODE")
    assert Settings(_env_file=None).assessment_mode == "hybrid"
    monkeypatch.setenv("ASSESSMENT_MODE", "checklist")
    assert Settings(_env_file=None).assessment_mode == "checklist"
    monkeypatch.setenv("ASSESSMENT_MODE", "vibes")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)
