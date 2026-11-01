"""CV parsing pipeline: PDF -> text -> structured profile."""
from .extract import extract_text_and_links
from .schema import Profile
from .structure import structure_profile_with_error


def parse_cv(pdf_path: str) -> tuple[Profile, str]:
    """Return the structured profile and the raw extracted text."""
    text, uris = extract_text_and_links(pdf_path)
    return structure_profile_with_error(text, uris)[0], text


def parse_cv_with_error(pdf_path: str) -> tuple[Profile, str, str | None]:
    """Like parse_cv, but also returns the model error when only the regex fallback profile is available."""
    text, uris = extract_text_and_links(pdf_path)
    profile, error = structure_profile_with_error(text, uris)
    return profile, text, error
