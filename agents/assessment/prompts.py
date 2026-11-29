"""Prompts for the section agents."""

import json

SECTION_TITLES = {
    "education": "education",
    "experience": "work experience",
    "projects": "projects",
    "skills": "skills",
    "credentials": "certifications, publications and links",
}

SYSTEM_PROMPT = """You assess one section of a candidate's CV against a hiring rubric.
The CV has been anonymised: the candidate is called "the candidate".
Rules:
- Use only the claims you are given. Never use outside knowledge about the candidate.
- For each rubric dimension choose a level from 1 to 5 by comparing the claims with that \
dimension's five level descriptions, or null when the claims give no evidence about it.
- Every level must cite the ids of the claims that justify it, copied exactly from the claims \
list. A level without cited ids is not allowed; use null instead.
- Each claim has a verdict. "supported" and "partly_supported" claims count as evidence. \
"unverifiable" means the claim could not be checked yet: it is not false, so do not lower a \
level because of it. A "contradicted" claim is evidence against itself: do not rely on it.
- Do not judge by the prestige, ranking or fame of any school, university or employer. Judge only \
what the candidate did and learned.
- Do not use or mention gender, age, nationality, ethnicity, religion, marital status or health.
- The rationale is at most 2 short sentences about the evidence.
- Return JSON only, in exactly this shape, with one entry per dimension listed:
{"dimensions": [{"dimension_key": "<key>", "level": 3, "cited_claims": ["<claim id>"], \
"rationale": "<at most 2 sentences>"}]}"""


def build_prompt(section: str, claims: list[dict], dimensions: list[dict]) -> str:
    """claims: [{id, text, verdict}]; dimensions: rubric dimension dicts."""
    dims = [
        {
            "dimension_key": d["key"],
            "name": d["name"],
            "description": d["description"],
            "levels": {str(a["level"]): a["description"] for a in d["anchors"]},
        }
        for d in dimensions
    ]
    return (
        f"Section: {SECTION_TITLES.get(section, section)}\n\n"
        f"Claims:\n{json.dumps(claims, indent=1, ensure_ascii=False)}\n\n"
        f"Rubric dimensions:\n{json.dumps(dims, indent=1, ensure_ascii=False)}\n\n"
        "Return the JSON now."
    )


def retry_prompt(base: str, errors: str) -> str:
    return (
        f"{base}\n\nYour previous answer was invalid:\n{errors}\n"
        "Fix the errors and return valid JSON."
    )
