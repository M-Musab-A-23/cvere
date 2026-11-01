"""Turn raw CV text into a Profile with the local model, then overwrite the parts that must be deterministic."""
import json
import logging
import re

from pydantic import ValidationError

from backend.app import llm

from .links import find_links
from .schema import Profile

logger = logging.getLogger(__name__)

MAX_CHARS = 12000
MAX_RETRIES = 2

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?<![\w])\+?\d[\d\s().-]{7,}\d(?![\w])")

SYSTEM_PROMPT = f"""You extract structured data from a CV.
Rules:
- Extract only what the CV states. Never invent values.
- Use null for any field the CV does not state, and [] for empty lists.
- Copy dates exactly as written in the CV.
- Return JSON that matches this JSON schema exactly, with no extra keys:
{json.dumps(Profile.model_json_schema())}"""


def find_email(text: str) -> str | None:
    match = EMAIL_RE.search(text)
    return match.group(0) if match else None


def find_phone(text: str) -> str | None:
    for match in PHONE_RE.finditer(text):
        value = match.group(0).strip()
        if 9 <= len(re.sub(r"\D", "", value)) <= 15:
            return value
    return None


def _regex_profile(text: str) -> Profile:
    first_line = next((line.strip() for line in text.splitlines() if line.strip()), None)
    return Profile(name=first_line, email=find_email(text), phone=find_phone(text))


def structure_profile(text: str, annotation_uris: list[str] | None = None) -> Profile:
    return structure_profile_with_error(text, annotation_uris)[0]


def structure_profile_with_error(text: str, annotation_uris: list[str] | None = None) -> tuple[Profile, str | None]:
    """Return the profile and, if the model step failed and the regex fallback was used, the error."""
    snippet = text[:MAX_CHARS]
    base_prompt = f"CV text:\n\n{snippet}\n\nReturn the JSON profile."
    prompt = base_prompt
    profile: Profile | None = None
    error: str | None = None

    for attempt in range(MAX_RETRIES + 1):
        try:
            raw = llm.generate_json(prompt, system=SYSTEM_PROMPT)
            profile = Profile.model_validate_json(raw)
            break
        except ValidationError as exc:
            logger.warning("Profile validation failed (attempt %d): %s", attempt + 1, exc)
            prompt = f"{base_prompt}\n\nYour previous answer was invalid:\n{exc}\nFix the errors and return valid JSON."
        except Exception as exc:  # model server down, timeout, bad response
            logger.warning("Model call failed (attempt %d): %s", attempt + 1, exc)
            error = f"Model call failed: {type(exc).__name__}: {exc}"
            break

    used_fallback = profile is None
    if used_fallback:
        logger.warning("Falling back to regex-only profile")
        profile = _regex_profile(text)

    profile.links = find_links(text, annotation_uris)
    profile.email = profile.email or find_email(text)
    profile.phone = profile.phone or find_phone(text)
    return profile, (error if used_fallback else None)
