"""CV parsing pipeline: PDF -> text -> structured profile."""

from .extract import extract_text_and_links
from .schema import Profile
from .structure import structure_profile


def parse_cv(pdf_path: str) -> tuple[Profile, str]:
    """Return the structured profile and the raw extracted text."""
    text, uris = extract_text_and_links(pdf_path)
    return structure_profile(text, uris), text
