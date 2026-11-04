import pytest
from pydantic import ValidationError

from backend.app.config import Settings


def test_assessment_mode_setting_defaults_to_hybrid_and_rejects_unknown_values(monkeypatch):
    monkeypatch.delenv("ASSESSMENT_MODE")
    assert Settings(_env_file=None).assessment_mode == "hybrid"
    monkeypatch.setenv("ASSESSMENT_MODE", "checklist")
    assert Settings(_env_file=None).assessment_mode == "checklist"
    monkeypatch.setenv("ASSESSMENT_MODE", "vibes")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)
