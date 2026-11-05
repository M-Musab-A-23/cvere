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


def test_job_timeouts_default_and_come_from_the_settings(monkeypatch):
    from backend.app import worker
    from backend.app.models import QueueKind

    assert worker.default_timeouts() == {
        QueueKind.parse: 900,
        QueueKind.rubric: 900,
        QueueKind.assess: 900,
        QueueKind.verify: 300,
        QueueKind.rank: 120,
        QueueKind.interview_kit: 900,
        QueueKind.expire_offers: 120,
        QueueKind.retention_sweep: 600,
    }
    monkeypatch.setattr(worker.settings, "job_timeout_verify", 45)
    assert worker.default_timeouts()[QueueKind.verify] == 45


def test_retention_period_defaults_to_180_days_after_close(monkeypatch):
    monkeypatch.delenv("RETENTION_DAYS_AFTER_CLOSE", raising=False)
    assert Settings(_env_file=None).retention_days_after_close == 180
    monkeypatch.setenv("RETENTION_DAYS_AFTER_CLOSE", "30")
    assert Settings(_env_file=None).retention_days_after_close == 30
