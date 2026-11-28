"""Shared fixtures and helpers for standalone agentic framework tests."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SAMPLE_CV_JD_WITH_BOILERPLATE = """Senior Computer Vision Engineer

About Us:
We are building the next generation of autonomous inspection robotics for manufacturing plants.

What You'll Do:
- Design and train real-time object detection and vision models in PyTorch.
- Deploy quantized inference pipelines to NVIDIA edge devices.
- Collaborate with robotics controls engineers on camera calibration workflows.

Minimum Qualifications:
- 4+ years of production experience building deep learning and computer vision pipelines.
- Bachelor's degree in Computer Science, Robotics, or a related field.
- Proficiency in Python, PyTorch, and OpenCV.

Preferred Qualifications:
- PhD in Computer Vision or Machine Learning is preferred.
- Experience with TensorRT or ONNX Runtime optimization.

Benefits & Perks:
- Comprehensive health, dental, and vision insurance coverage for you and your family.
- 401(k) matching up to 5% and unlimited PTO.
Salary range: $150,000 - $185,000 annually.

Equal Opportunity Employer:
We are an equal opportunity employer and value diversity regardless of age, gender, religion, \
nationality, or disability.
"""


def make_anchors(prefix: str = "Observable evidence") -> list[dict]:
    """Return valid 5-level anchor dictionaries (levels 1 through 5)."""
    return [{"level": lvl, "description": f"{prefix} level {lvl}"} for lvl in range(1, 6)]


def make_dimension(
    key: str,
    *,
    name: str | None = None,
    weight: float = 1.0,
    must_have: bool = False,
    evidence_sources: list[str] | None = None,
    anchors: list[dict] | None = None,
    **extra,
) -> dict:
    """Build a valid dimension payload matching our schema contract."""
    return {
        "key": key,
        "name": name or key.replace("_", " ").title(),
        "description": f"Demonstrated capability in {key.replace('_', ' ')}.",
        "weight": weight,
        "must_have": must_have,
        "evidence_sources": ["cv"] if evidence_sources is None else evidence_sources,
        "anchors": make_anchors(key) if anchors is None else anchors,
        **extra,
    }


def make_rubric_payload(*keys: str, weights: list[float] | None = None) -> dict:
    """Build a valid RubricDraft payload dict with 3+ dimensions."""
    dim_keys = keys or ("python_engineering", "system_architecture", "automated_testing")
    dim_weights = weights or [1.0] * len(dim_keys)
    return {
        "dimensions": [
            make_dimension(k, weight=w) for k, w in zip(dim_keys, dim_weights, strict=True)
        ]
    }
