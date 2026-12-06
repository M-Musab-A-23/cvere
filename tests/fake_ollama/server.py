"""A stand-in for the Ollama server, for the end-to-end tests. No model is ever loaded.

It answers the three endpoints the app uses (`/api/generate`, `/api/tags`, `/api/embeddings`).
`/api/generate` recognises which agent is asking from its system prompt and returns a
deterministic, schema-valid JSON answer built from the fixtures in `fixtures/`:

    rubric        fixtures/rubric.json, as is
    cv            fixtures/cv_profiles.json, the profile whose `match` text is in the CV
    checklist     fixtures/assessment.json: yes up to the level of the first matching rule
    holistic      fixtures/assessment.json: that level, citing the section's claims
    interview_kit fixtures/interview_kit.json: two questions per dimension of the stage

Answers that depend on the prompt (claim ids, dimension keys) are read from the JSON blocks of
the prompt itself. Run it with:

    uvicorn tests.fake_ollama.server:app --port 11435
"""

from __future__ import annotations

import hashlib
import json
import re
from functools import cache
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

FIXTURES = Path(__file__).parent / "fixtures"
MODEL = "qwen2.5:3b"
EMBEDDING_SIZE = 16

# The first words of each agent's system prompt (agents/*/prompt*.py, structure.py, kit.py).
KINDS = {
    "You are an expert hiring rubric designer": "rubric",
    "You design hiring rubrics": "rubric",
    "You plan the high-level dimension outline for a hiring rubric": "rubric_skeleton",
    "You author one detailed hiring rubric dimension": "rubric_dimension",
    "You critique a hiring rubric against a job description": "rubric_critic",
    "You revise one flagged hiring rubric dimension": "rubric_revise",
    "You extract structured data from a CV": "cv",
    "You judge whether the claims": "checklist",
    "You assess one section": "holistic",
    "You prepare structured interview questions": "interview_kit",
}

app = FastAPI(title="Fake Ollama")
calls: list[dict] = []  # every generate call, for /_calls (the tests read it)


@cache
def fixture(name: str):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def kind_of(system: str | None, prompt: str) -> str | None:
    text = (system or "").lstrip() or prompt.lstrip()
    for start, kind in KINDS.items():
        if text.startswith(start):
            return kind
    return None


def json_after(text: str, marker: str):
    """The JSON value that starts right after `marker` in `text` (None if there is none)."""
    index = text.find(marker)
    if index < 0:
        return None
    rest = text[index + len(marker) :].lstrip()
    try:
        value, _ = json.JSONDecoder().raw_decode(rest)
    except ValueError:
        return None
    return value


def max_level(claims_text: str) -> int:
    rules = fixture("assessment.json")
    lowered = claims_text.lower()
    for rule in rules["rules"]:
        if rule["contains"].lower() in lowered:
            return int(rule["max_level"])
    return int(rules["default_max_level"])


# ---------- answers ----------
def answer_rubric(prompt: str) -> dict:
    return fixture("rubric.json")


def answer_rubric_skeleton(prompt: str) -> dict:
    base = fixture("rubric.json")
    raw_dims = base.get("dimensions", [])
    total = sum(float(d.get("weight", 1.0)) for d in raw_dims) or 1.0
    dims = []
    for dim in raw_dims:
        dims.append(
            {
                "key": dim["key"],
                "name": dim["name"],
                "description": dim["description"],
                "weight": round(float(dim.get("weight", 1.0)) / total, 3),
                "must_have": bool(dim.get("must_have", False)),
                "evidence_sources": list(dim.get("evidence_sources") or ["cv"]),
            }
        )
    if dims:
        dims[-1]["weight"] = round(1.0 - sum(d["weight"] for d in dims[:-1]), 3)
    return {
        "dimensions": dims,
        "notes": list(base.get("notes") or []),
    }


def answer_rubric_dimension(prompt: str) -> dict:
    spec = json_after(prompt, "Target Dimension Specification:") or {}
    base = fixture("rubric.json")
    by_key = {d["key"]: d for d in base.get("dimensions", [])}
    key = str(spec.get("key") or "python")
    matched = by_key.get(key) or {}
    name = str(spec.get("name") or matched.get("name") or key.replace("_", " ").title())
    description = str(
        spec.get("description") or matched.get("description") or f"Evaluates {name} deliverables."
    )
    weight = float(
        spec.get("weight") if spec.get("weight") is not None else matched.get("weight", 0.25)
    )
    must_have = bool(
        spec.get("must_have") if "must_have" in spec else matched.get("must_have", False)
    )
    evidence_sources = list(
        spec.get("evidence_sources") or matched.get("evidence_sources") or ["cv"]
    )
    anchors = matched.get("anchors")
    if not anchors:
        anchors = [
            {"level": 1, "description": f"No {name} artifact or project work is documented."},
            {
                "level": 2,
                "description": (
                    f"Completed introductory coursework involving {name} without deployment."
                ),
            },
            {
                "level": 3,
                "description": f"Built and delivered at least 1 project using {name} with tests.",
            },
            {
                "level": 4,
                "description": (
                    f"Maintained production deliverables in {name} with automated tests."
                ),
            },
            {
                "level": 5,
                "description": (
                    f"Architected and published multi-year production systems in {name}."
                ),
            },
        ]
    return {
        "key": key,
        "name": name,
        "description": description,
        "weight": weight,
        "must_have": must_have,
        "evidence_sources": evidence_sources,
        "anchors": anchors,
    }


_FAKE_VAGUE_RE = re.compile(
    r"\b(?:good|excellent|strong|proficient|familiar|knowledge of|"
    r"understanding of|experience with)\b",
    re.IGNORECASE,
)


def answer_rubric_critic(prompt: str) -> dict:
    payload = json_after(prompt, "Current Rubric JSON:") or {}
    dims = payload.get("dimensions") or []
    verdicts = []
    for dim in dims:
        key = str(dim.get("key") or "")
        anchor_text = " ".join(str(a.get("description") or "") for a in (dim.get("anchors") or []))
        if _FAKE_VAGUE_RE.search(anchor_text):
            verdicts.append(
                {
                    "dimension_key": key,
                    "verdict": "revise",
                    "issue_codes": ["vague_anchor"],
                    "reason": "Anchors rely on vague adjectives instead of concrete deliverables.",
                    "proposed_must_have": None,
                }
            )
        else:
            verdicts.append(
                {
                    "dimension_key": key,
                    "verdict": "ok",
                    "issue_codes": [],
                    "reason": "Anchors are concrete and observable.",
                    "proposed_must_have": None,
                }
            )
    return {"verdicts": verdicts}


def answer_rubric_revise(prompt: str) -> dict:
    dim = json_after(prompt, "Target Dimension:") or {}
    key = str(dim.get("key") or "python")
    name = str(dim.get("name") or key.replace("_", " ").title())
    description = str(dim.get("description") or f"Evaluates {name} deliverables.")
    weight = float(dim.get("weight") if dim.get("weight") is not None else 0.25)
    must_have = bool(dim.get("must_have", False))
    evidence_sources = list(dim.get("evidence_sources") or ["cv", "code_repos"])
    anchors = [
        {"level": 1, "description": f"No {name} project or repository artifacts are documented."},
        {
            "level": 2,
            "description": f"Built introductory coursework in {name} without automated tests.",
        },
        {
            "level": 3,
            "description": (
                f"Built and tested at least 1 {name} project in a repository with CI/CD."
            ),
        },
        {
            "level": 4,
            "description": (
                f"Deployed and maintained production {name} services with automated tests."
            ),
        },
        {
            "level": 5,
            "description": (
                f"Architected and maintained multi-year production {name} pipelines and systems."
            ),
        },
    ]
    return {
        "key": key,
        "name": name,
        "description": description,
        "weight": weight,
        "must_have": must_have,
        "evidence_sources": evidence_sources,
        "anchors": anchors,
    }


def answer_cv(prompt: str) -> dict:
    profiles = fixture("cv_profiles.json")
    for entry in profiles["profiles"]:
        if entry["match"] in prompt:
            return entry["profile"]
    return profiles["default"]


def answer_checklist(prompt: str) -> dict:
    claims = json_after(prompt, "Claims:") or []
    dims = json_after(prompt, "Statements to check, by dimension and level:") or {}
    ids = [c["id"] for c in claims if isinstance(c, dict) and "id" in c]
    top = max_level(json.dumps(claims, ensure_ascii=False))
    return {
        key: {
            level: {"cited": ids if int(level) <= top else [], "met": int(level) <= top}
            for level in questions
        }
        for key, questions in dims.items()
    }


def answer_holistic(prompt: str) -> dict:
    claims = json_after(prompt, "Claims:") or []
    dims = json_after(prompt, "Rubric dimensions:") or []
    ids = [c["id"] for c in claims if isinstance(c, dict) and "id" in c]
    level = max_level(json.dumps(claims, ensure_ascii=False)) if ids else None
    rationale = fixture("assessment.json")["holistic_rationale"]
    return {
        "dimensions": [
            {
                "dimension_key": d["dimension_key"],
                "level": level,
                "cited_claims": ids if level else [],
                "rationale": rationale if level else "",
            }
            for d in dims
        ]
    }


def answer_interview_kit(prompt: str) -> dict:
    payload = json_after(prompt, "\n\n") or {}
    templates = fixture("interview_kit.json")
    dimensions = []
    for dim in payload.get("dimensions", []):
        anchors = dim.get("anchors") or {}
        strong = templates["strong_answer"].format(
            anchor=(anchors.get("4") or dim.get("description") or "").rstrip(".") + "."
        )
        questions = []
        for claim in (dim.get("check") or [])[:1]:
            text = re.sub(r"\s+", " ", claim.get("text", "")).rstrip(".")
            questions.append(
                {
                    "text": templates["verify_question"].format(claim=text),
                    "purpose": "verify a claim",
                    "claim_id": claim.get("claim_id"),
                    "strong_answer": strong,
                }
            )
        for template in templates["questions"]:
            if template["purpose"] == "fill a gap" and not dim.get("little_evidence"):
                continue
            questions.append(
                {
                    "text": template["text"].format(name_lower=dim.get("name", "").lower()),
                    "purpose": template["purpose"],
                    "claim_id": None,
                    "strong_answer": strong,
                }
            )
        dimensions.append({"key": dim.get("key"), "questions": questions[:3]})
    return {"dimensions": dimensions}


ANSWERS = {
    "rubric": answer_rubric,
    "rubric_skeleton": answer_rubric_skeleton,
    "rubric_dimension": answer_rubric_dimension,
    "rubric_critic": answer_rubric_critic,
    "rubric_revise": answer_rubric_revise,
    "cv": answer_cv,
    "checklist": answer_checklist,
    "holistic": answer_holistic,
    "interview_kit": answer_interview_kit,
}


# ---------- endpoints ----------
class GenerateRequest(BaseModel):
    model: str = MODEL
    prompt: str = ""
    system: str | None = None
    stream: bool = False
    format: str | dict | None = None
    options: dict | None = None


class EmbeddingsRequest(BaseModel):
    model: str = MODEL
    prompt: str = ""


@app.post("/api/generate")
def generate(request: GenerateRequest) -> dict:
    kind = kind_of(request.system, request.prompt)
    calls.append({"kind": kind, "chars": len(request.prompt)})
    if kind is None:
        raise HTTPException(status_code=400, detail="The fake model does not know this prompt")
    answer = ANSWERS[kind](request.prompt)
    return {
        "model": request.model,
        "created_at": "2026-01-01T00:00:00Z",
        "response": json.dumps(answer, ensure_ascii=False),
        "done": True,
    }


@app.get("/api/tags")
def tags() -> dict:
    return {
        "models": [
            {"name": MODEL, "model": MODEL, "size": 0, "digest": "fake", "details": {}},
        ]
    }


@app.post("/api/embeddings")
def embeddings(request: EmbeddingsRequest) -> dict:
    """A fixed vector per text: the bytes of its SHA-256 scaled to -1..1."""
    digest = hashlib.sha256(request.prompt.encode("utf-8")).digest()
    return {"embedding": [round(b / 127.5 - 1, 4) for b in digest[:EMBEDDING_SIZE]]}


@app.get("/_calls")
def list_calls() -> dict:
    """How many calls of each kind were made (for checks and debugging)."""
    counts: dict[str, int] = {}
    for call in calls:
        counts[str(call["kind"])] = counts.get(str(call["kind"]), 0) + 1
    return {"total": len(calls), "by_kind": counts}
