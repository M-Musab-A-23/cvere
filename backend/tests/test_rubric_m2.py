"""Unit tests for the dynamic agentic rubric generator and fallback components.

Tests:
- Dynamic prompt construction and error retry formatting (agents/rubric/prompt.py)
- Domain-adaptive fallback rubric generation across diverse roles (agents/rubric/fallback.py)
- Arbitrary role structural fallback (roles outside standard domains)
- Constraint enforcement: must-have caps, soft-skill stripping, 5-level anchors,
  weight normalization
"""

from __future__ import annotations

import pytest

from agents.rubric.fallback import FALLBACK_WARNING, fallback_rubric
from agents.rubric.generate import enforce_must_have_cap, strip_soft_skill_must_haves
from agents.rubric.lint import MAX_MUST_HAVE
from agents.rubric.prompt import MAX_CHARS, SYSTEM_PROMPT, build_prompt, retry_prompt
from agents.rubric.schema import (
    MAX_DIMENSIONS,
    MIN_DIMENSIONS,
    Dimension,
    RubricDraft,
    ScoringAnchor,
)

# ---------------------------------------------------------------------------
# Test Job Descriptions across diverse domains
# ---------------------------------------------------------------------------

DEVOPS_POSTING = (
    "Senior DevOps Engineer",
    "Manage our Kubernetes clusters, Terraform IaC, AWS cloud infrastructure, "
    "and CI/CD pipelines.",
)

PROFESSOR_POSTING = (
    "Assistant Professor in Computer Science",
    "Tenure-track faculty position. Requires an earned PhD, teaching pedagogy "
    "in undergraduate courses, and peer-reviewed research publications.",
)

LECTURER_POSTING = (
    "Lecturer in Computer Science",
    "Teaching-focused faculty position. Deliver undergraduate lectures, develop "
    "laboratory curriculum, and advise students.",
)

ML_POSTING = (
    "Machine Learning Engineer",
    "Train and deploy deep learning models using PyTorch and Hugging Face. "
    "Build MLOps pipelines and feature stores.",
)

SWE_POSTING = (
    "Backend Software Engineer",
    "Design and maintain scalable REST APIs with Python and FastAPI, PostgreSQL "
    "databases, and automated testing.",
)

ARBITRARY_NON_TECH_POSTING = (
    "Hospital Operations Coordinator",
    "Coordinate daily clinical staffing schedules, oversee departmental supply "
    "logistics, and ensure compliance with healthcare safety standards.",
)

VAGUE_POSTING = ("General Helper", "Assist with general tasks around the facility as needed.")


# ---------------------------------------------------------------------------
# Prompt tests
# ---------------------------------------------------------------------------

class TestPromptGeneration:
    def test_build_prompt_basic(self):
        prompt = build_prompt("Backend Engineer", "Build REST APIs.", "Python required.")
        assert "Backend Engineer" in prompt
        assert "Build REST APIs" in prompt
        assert "Python required" in prompt
        assert "Job Title:" in prompt
        assert "Requirements:" in prompt
        assert "Job Description:" in prompt
        assert "3 to 8" in SYSTEM_PROMPT

    def test_build_prompt_empty_requirements(self):
        prompt = build_prompt("Data Analyst", "Analyze SQL queries.")
        assert "Data Analyst" in prompt
        assert "Analyze SQL queries" in prompt

    def test_build_prompt_truncation(self):
        long_description = "Keyword " * 3000
        prompt = build_prompt("Large JD", long_description)
        assert len(prompt) < MAX_CHARS + 500

    def test_retry_prompt_feedback(self):
        base = "Original prompt"
        retry = retry_prompt(base, "Missing anchor level 3 in dimension 'database'")
        assert "previous answer was invalid" in retry
        assert "Missing anchor level 3" in retry
        assert "3 to 8" in retry


# ---------------------------------------------------------------------------
# Fallback Rubric tests
# ---------------------------------------------------------------------------

class TestFallbackRubric:
    def _combined_text(self, rubric: RubricDraft) -> str:
        return " ".join(
            f"{d.key} {d.name} {d.description}".lower() for d in rubric.dimensions
        )

    def test_academic_fallback(self):
        rubric = fallback_rubric(*PROFESSOR_POSTING)
        combined = self._combined_text(rubric)
        assert MIN_DIMENSIONS <= len(rubric.dimensions) <= MAX_DIMENSIONS
        assert rubric.source == "fallback"
        assert FALLBACK_WARNING in rubric.warnings
        assert all(d.weight <= 0.4 for d in rubric.dimensions)
        assert sum(d.weight for d in rubric.dimensions) == pytest.approx(1.0)
        assert any("publications" in d.evidence_sources for d in rubric.dimensions)
        assert any("certifications" in d.evidence_sources for d in rubric.dimensions)
        assert "phd" in combined
        assert "research" in combined and "publication" in combined

    def test_lecturer_fallback_teaching_weighted_higher(self):
        rubric = fallback_rubric(*LECTURER_POSTING)
        combined = self._combined_text(rubric)
        assert MIN_DIMENSIONS <= len(rubric.dimensions) <= MAX_DIMENSIONS
        assert rubric.source == "fallback"
        assert FALLBACK_WARNING in rubric.warnings
        assert all(d.weight <= 0.4 for d in rubric.dimensions)
        assert sum(d.weight for d in rubric.dimensions) == pytest.approx(1.0)
        assert any("interview" in d.evidence_sources for d in rubric.dimensions)
        assert not any("publications" in d.evidence_sources for d in rubric.dimensions)
        assert "teaching" in combined or "advise" in combined

    def test_devops_fallback(self):
        rubric = fallback_rubric(*DEVOPS_POSTING)
        combined = self._combined_text(rubric)
        assert MIN_DIMENSIONS <= len(rubric.dimensions) <= MAX_DIMENSIONS
        assert rubric.source == "fallback"
        assert all(d.weight <= 0.4 for d in rubric.dimensions)
        assert sum(d.weight for d in rubric.dimensions) == pytest.approx(1.0)
        assert any("code_repos" in d.evidence_sources for d in rubric.dimensions)
        assert "kubernetes" in combined
        assert "ci" in combined

    def test_ml_fallback(self):
        rubric = fallback_rubric(*ML_POSTING)
        combined = self._combined_text(rubric)
        assert MIN_DIMENSIONS <= len(rubric.dimensions) <= MAX_DIMENSIONS
        assert rubric.source == "fallback"
        assert all(d.weight <= 0.4 for d in rubric.dimensions)
        assert sum(d.weight for d in rubric.dimensions) == pytest.approx(1.0)
        assert any("code_repos" in d.evidence_sources for d in rubric.dimensions)
        assert "deep_learning" in combined or "deep learning" in combined
        assert "mlops" in combined

    def test_swe_fallback(self):
        rubric = fallback_rubric(*SWE_POSTING)
        combined = self._combined_text(rubric)
        assert MIN_DIMENSIONS <= len(rubric.dimensions) <= MAX_DIMENSIONS
        assert rubric.source == "fallback"
        assert all(d.weight <= 0.4 for d in rubric.dimensions)
        assert sum(d.weight for d in rubric.dimensions) == pytest.approx(1.0)
        assert any("code_repos" in d.evidence_sources for d in rubric.dimensions)
        assert "rest" in combined
        assert "testing" in combined

    def test_arbitrary_non_tech_role_fallback(self):
        rubric = fallback_rubric(*ARBITRARY_NON_TECH_POSTING)
        combined = self._combined_text(rubric)
        assert MIN_DIMENSIONS <= len(rubric.dimensions) <= MAX_DIMENSIONS
        assert rubric.source == "fallback"
        assert all(d.weight <= 0.4 for d in rubric.dimensions)
        assert sum(d.weight for d in rubric.dimensions) == pytest.approx(1.0)
        assert any("certifications" in d.evidence_sources for d in rubric.dimensions)
        assert any("interview" in d.evidence_sources for d in rubric.dimensions)
        assert "clinical" in combined
        assert "compliance" in combined

    def test_vague_posting_fallback(self):
        rubric = fallback_rubric(*VAGUE_POSTING)
        assert MIN_DIMENSIONS <= len(rubric.dimensions) <= MAX_DIMENSIONS
        assert rubric.source == "fallback"

    def test_all_anchors_have_five_levels(self):
        postings = [
            PROFESSOR_POSTING,
            LECTURER_POSTING,
            DEVOPS_POSTING,
            ML_POSTING,
            SWE_POSTING,
            ARBITRARY_NON_TECH_POSTING,
            VAGUE_POSTING,
        ]
        for posting in postings:
            rubric = fallback_rubric(*posting)
            for dim in rubric.dimensions:
                assert len(dim.anchors) == 5, (
                    f"Dim {dim.key} in {posting[0]} has {len(dim.anchors)} anchors"
                )
                levels = [a.level for a in dim.anchors]
                assert levels == [1, 2, 3, 4, 5]

    def test_weights_sum_to_one(self):
        postings = [PROFESSOR_POSTING, DEVOPS_POSTING, SWE_POSTING, ARBITRARY_NON_TECH_POSTING]
        for posting in postings:
            rubric = fallback_rubric(*posting)
            assert sum(d.weight for d in rubric.dimensions) == pytest.approx(1.0)

    def test_must_have_count_bounded(self):
        postings = [PROFESSOR_POSTING, DEVOPS_POSTING, ML_POSTING, SWE_POSTING]
        for posting in postings:
            rubric = fallback_rubric(*posting)
            must_haves = [d for d in rubric.dimensions if d.must_have]
            assert len(must_haves) <= MAX_MUST_HAVE


# ---------------------------------------------------------------------------
# Constraint Enforcement tests
# ---------------------------------------------------------------------------

class TestConstraintEnforcement:
    def test_strip_soft_skills(self):
        anchors = [ScoringAnchor(level=i, description=f"Level {i}") for i in range(1, 6)]
        dims = [
            Dimension(
                key="python",
                name="Python",
                description="Code",
                weight=1.0,
                must_have=True,
                evidence_sources=["cv"],
                anchors=anchors,
            ),
            Dimension(
                key="communication",
                name="Communication",
                description="Talk",
                weight=1.0,
                must_have=True,
                evidence_sources=["cv"],
                anchors=anchors,
            ),
            Dimension(
                key="teamwork",
                name="Teamwork",
                description="Team",
                weight=1.0,
                must_have=True,
                evidence_sources=["cv"],
                anchors=anchors,
            ),
        ]
        draft = RubricDraft(dimensions=dims)
        draft = strip_soft_skill_must_haves(draft)
        by_key = {d.key: d for d in draft.dimensions}
        assert by_key["python"].must_have is True
        assert by_key["communication"].must_have is False
        assert by_key["teamwork"].must_have is False

    def test_must_have_cap_demotes_lowest_weighted(self):
        anchors = [ScoringAnchor(level=i, description=f"Level {i}") for i in range(1, 6)]
        dims = [
            Dimension(
                key="dim1",
                name="Dim 1",
                description="desc",
                weight=0.4,
                must_have=True,
                evidence_sources=["cv"],
                anchors=anchors,
            ),
            Dimension(
                key="dim2",
                name="Dim 2",
                description="desc",
                weight=0.3,
                must_have=True,
                evidence_sources=["cv"],
                anchors=anchors,
            ),
            Dimension(
                key="dim3",
                name="Dim 3",
                description="desc",
                weight=0.2,
                must_have=True,
                evidence_sources=["cv"],
                anchors=anchors,
            ),
            Dimension(
                key="dim4",
                name="Dim 4",
                description="desc",
                weight=0.1,
                must_have=True,
                evidence_sources=["cv"],
                anchors=anchors,
            ),
        ]
        draft = RubricDraft(dimensions=dims)
        draft = enforce_must_have_cap(draft)
        by_key = {d.key: d for d in draft.dimensions}
        # MAX_MUST_HAVE = 3; lowest weighted (dim4) should lose must_have
        assert by_key["dim1"].must_have is True
        assert by_key["dim2"].must_have is True
        assert by_key["dim3"].must_have is True
        assert by_key["dim4"].must_have is False
