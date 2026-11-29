"""Turn raw CV text into a Profile with the local model, then overwrite deterministic parts."""

import json
import logging
import re
from urllib.parse import urlsplit

from pydantic import ValidationError

from backend.app import llm

from .links import dedupe_key, find_links, normalise_url
from .schema import Link, Profile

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


def _blank(value: str | None) -> bool:
    return value is None or not value.strip()


# list field -> fields that identify an entry; an entry where all of them are empty is dropped
_IDENTIFYING = {
    "education": ("institution", "degree"),
    "experience": ("title", "organization"),
    "projects": ("name",),
    "publications": ("title",),
    "certifications": ("name",),
}


def clean_entries(profile: Profile) -> None:
    """Drop entries with no identifying fields, then exact duplicates."""
    for field, keys in _IDENTIFYING.items():
        kept, seen = [], []
        for entry in getattr(profile, field):
            if all(_blank(getattr(entry, key)) for key in keys):
                continue
            dumped = entry.model_dump()
            if dumped in seen:
                continue
            seen.append(dumped)
            kept.append(entry)
        setattr(profile, field, kept)


MIN_PROJECT_NAME_CHARS = 4


def _squash(value: str) -> str:
    return re.sub(r"[-_\s]", "", value.lower())


def _reconcile(raw: str | None, by_key: dict[str, Link]) -> str | None:
    """Replace a model-supplied link with the deterministic one it matches, or null if none does."""
    url = normalise_url(raw) if raw and raw.strip() else None
    match = by_key.get(dedupe_key(url)) if url else None
    return match.url if match else None


def reconcile_links(profile: Profile) -> None:
    """The model may not invent links: keep only those that deterministic extraction also found."""
    by_key = {dedupe_key(link.url): link for link in profile.links if link.url}
    for entry in (*profile.projects, *profile.publications, *profile.certifications):
        entry.link = _reconcile(entry.link, by_key)

    for entries, kind in (
        (profile.certifications, "certificate"),
        (profile.publications, "publication"),
    ):
        candidates = [link for link in profile.links if link.kind == kind]
        if len(entries) == 1 and len(candidates) == 1 and not entries[0].link:
            entries[0].link = candidates[0].url

    for project in profile.projects:
        if project.link or _blank(project.name):
            continue
        name = _squash(project.name)
        if len(name) < MIN_PROJECT_NAME_CHARS:
            continue
        for link in profile.links:
            segments = urlsplit(link.url).path.split("/") if link.url else []
            if name in {_squash(segment) for segment in segments if segment}:
                project.link = link.url
                break


def _regex_profile(text: str) -> Profile:
    first_line = next((line.strip() for line in text.splitlines() if line.strip()), None)
    return Profile(name=first_line, email=find_email(text), phone=find_phone(text))


def structure_profile(text: str, annotation_uris: list[str] | None = None) -> Profile:
    return structure_profile_with_error(text, annotation_uris)[0]


def structure_profile_with_error(
    text: str, annotation_uris: list[str] | None = None
) -> tuple[Profile, str | None]:
    """Return the profile and, if the model step failed and regex fallback was used, the error."""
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
            prompt = (
                f"{base_prompt}\n\nYour previous answer was invalid:\n{exc}\n"
                "Fix the errors and return valid JSON."
            )
        except Exception as exc:  # model server down, timeout, bad response
            logger.warning("Model call failed (attempt %d): %s", attempt + 1, exc)
            error = f"Model call failed: {type(exc).__name__}: {exc}"
            break

    used_fallback = profile is None
    if used_fallback:
        logger.warning("Falling back to regex-only profile")
        profile = _regex_profile(text)

    clean_entries(profile)
    profile.links = find_links(text, annotation_uris)
    reconcile_links(profile)
    profile.email = profile.email or find_email(text)
    profile.phone = profile.phone or find_phone(text)
    return profile, (error if used_fallback else None)
