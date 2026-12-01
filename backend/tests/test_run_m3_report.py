import json
from pathlib import Path

import pytest

from backend.tests.test_parsing import make_pdf


@pytest.fixture
def cv_pdf(tmp_path):
    return Path(make_pdf(tmp_path / "cv.pdf"))


def test_report_generator_runs_with_mocked_llm(cv_pdf, tmp_path, monkeypatch):
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    import scripts.run_m3_on_cvs as runner

    monkeypatch.setattr(
        "backend.app.llm.generate_json",
        lambda *a, **k: json.dumps({"name": "Jane Doe", "skills": ["Python"]}),
    )
    out_dir = tmp_path / "reports"
    rec = runner.process_one(cv_pdf, out_dir)
    assert Path(rec["md"]).is_file()
    assert Path(rec["json"]).is_file()
    md_text = Path(rec["md"]).read_text(encoding="utf-8")
    assert "## Checks" in md_text
    assert "## Security" in md_text
    assert "## Structured profile" in md_text
    assert "## Links" in md_text
    assert "## My review checklist" in md_text
    assert "## Raw JSON" in md_text
    data = json.loads(Path(rec["json"]).read_text(encoding="utf-8"))
    assert data["profile"] is not None
    assert "raw_text" in data
    assert "clean_text" in data
