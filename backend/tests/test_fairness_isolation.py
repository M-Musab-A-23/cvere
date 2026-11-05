"""Demographic data never reaches scoring (M9).

A static check: no module under agents/ (parsing, rubric, assessment, verification, ranking,
interview kit, decision packet) and none of the backend modules that score, rank, verify,
shortlist, interview or decide imports the DemographicResponse model, its answer enums or the
fairness package, or names the demographic_responses table.
"""

import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "backend" / "app"

SCORING_MODULES = [
    *sorted((ROOT / "agents").rglob("*.py")),
    *(
        APP / f"{name}.py"
        for name in (
            "assessment_service",
            "decision_service",
            "feedback_service",
            "handlers",
            "interview_service",
            "offer_service",
            "parse_service",
            "ranking_service",
            "scheduling_service",
            "scorecard_service",
            "shortlist_service",
            "timeline",
            "verification_service",
            "worker",
        )
    ),
    *(
        APP / "routers" / f"{name}.py"
        for name in (
            "applications",
            "board",
            "candidate",
            "compare",
            "decisions",
            "feedback",
            "interview_plan",
            "interviews",
            "offers",
            "ranking",
            "rubrics",
            "scheduling",
            "scorecards",
        )
    ),
]
FORBIDDEN_NAMES = {
    "DemographicResponse",
    "Gender",
    "AgeBand",
    "DisabilityAnswer",
    "FirstGenerationAnswer",
    "self_id",
}
FORBIDDEN_MODULE_PARTS = {"fairness", "demographics", "self_id"}
FORBIDDEN_TEXT = ("demographic_responses", "DemographicResponse")


def violations(source: str) -> list[str]:
    """What in this source reaches the demographic data."""
    found = [f"mentions {t}" for t in FORBIDDEN_TEXT if t in source]
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.ImportFrom):
            parts = set((node.module or "").split("."))
            if parts & FORBIDDEN_MODULE_PARTS:
                found.append(f"imports from {node.module}")
            found += [f"imports {a.name}" for a in node.names if a.name in FORBIDDEN_NAMES]
            found += [f"imports {a.name}" for a in node.names if a.name in FORBIDDEN_MODULE_PARTS]
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if set(alias.name.split(".")) & FORBIDDEN_MODULE_PARTS:
                    found.append(f"imports {alias.name}")
        elif isinstance(node, ast.Attribute) and node.attr in FORBIDDEN_NAMES:
            found.append(f"uses .{node.attr}")
    return found


def test_the_list_of_scoring_modules_is_real():
    missing = [str(p.relative_to(ROOT)) for p in SCORING_MODULES if not p.is_file()]
    assert not missing, f"renamed or removed, update the list: {missing}"
    agents = [p for p in SCORING_MODULES if "agents" in p.parts]
    for part in ("parsing", "rubric", "assessment", "verification", "ranking", "interview"):
        assert any(part in p.parts for p in agents), part
    assert any(p.name == "packet.py" for p in agents)  # the decision packet


@pytest.mark.parametrize(
    "path", SCORING_MODULES, ids=lambda p: str(p.relative_to(ROOT)).replace("\\", "/")
)
def test_no_scoring_module_reaches_the_demographic_data(path):
    assert violations(path.read_text(encoding="utf-8")) == []


@pytest.mark.parametrize(
    "source",
    [
        "from backend.app.models import DemographicResponse",
        "from ..models import Application, Gender",
        "from ..fairness import self_id",
        "from backend.app.fairness.self_id import response_of",
        "import backend.app.fairness.metrics",
        "from . import models\nrows = db.query(models.DemographicResponse).all()",
        "rows = db.execute(text('SELECT * FROM demographic_responses'))",
        "from .routers import demographics",
    ],
)
def test_the_check_catches_each_way_in(source):
    assert violations(source)


def test_the_check_lets_ordinary_code_through():
    assert violations("from ..models import Application, Assessment\nx = a.stage") == []
