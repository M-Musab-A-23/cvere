"""Prompt for the rubric generator."""

import json

from .lint import MAX_MUST_HAVE
from .schema import MAX_DIMENSIONS, MIN_DIMENSIONS

MAX_CHARS = 6000

EXAMPLE = {
    "dimensions": [
        {
            "key": "api_development",
            "name": "API development",
            "description": "Designs and builds web APIs.",
            "weight": 3,
            "must_have": True,
            "evidence_sources": ["cv", "code_repos"],
            "anchors": [
                {"level": 1, "description": "No API work is mentioned."},
                {"level": 2, "description": "Mentions APIs only as a listed skill."},
                {"level": 3, "description": "One course or small project that exposes an API."},
                {"level": 4, "description": "A deployed API with authentication and a database."},
                {"level": 5, "description": "Several maintained APIs with tests and public code."},
            ],
        }
    ],
    "notes": ["Assumed an entry-level role because the posting says junior."],
}

SYSTEM_PROMPT = f"""You design hiring rubrics. Given a job posting, return a scoring rubric as JSON.
Rules:
- Return JSON only, with the keys "dimensions" and "notes". No other text.
- Create {MIN_DIMENSIONS} to {MAX_DIMENSIONS} dimensions. Each must come from what the posting \
asks for; do not add generic or unrelated dimensions.
- "key" is a unique snake_case slug. "weight" is a positive number showing relative importance \
(weights are normalised later).
- "must_have" is true only for requirements the posting explicitly marks as required, \
mandatory or "must". Soft skills (communication, teamwork, attitude) are never must_have. Use at \
most {MAX_MUST_HAVE} must_have dimensions; when unsure, use false.
- "evidence_sources" is a non-empty list drawn from: cv, links, code_repos, publications, \
certifications, interview.
- "anchors" has exactly five entries, levels 1 to 5. Each describes observable evidence a reviewer \
could find in a CV or linked work (projects, repositories, years of use, deployed systems). \
Do not use vague adjectives such as "good" or "excellent" on their own.
- Never use age, gender, nationality, religion, marital status, appearance, disability, or \
university prestige as a criterion, even if the posting mentions them.
- "notes" lists short assumptions you made.
Example of the format (one dimension shown; you must return several):
{json.dumps(EXAMPLE)}"""


def build_prompt(title: str, description: str, requirements: str) -> str:
    posting = f"Title: {title}\n\nDescription:\n{description}"
    if requirements.strip():
        posting += f"\n\nRequirements:\n{requirements}"
    return f"Job posting:\n\n{posting[:MAX_CHARS]}\n\nReturn the JSON rubric."


def retry_prompt(base: str, error: str) -> str:
    return (
        f"{base}\n\nYour previous answer was invalid:\n{error}\n"
        "Fix the errors and return valid JSON."
    )
