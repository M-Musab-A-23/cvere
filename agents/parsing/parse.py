"""CV parsing pipeline: PDF -> text -> structured profile."""

from .extract import extract_document
from .schema import Profile
from .structure import structure_profile


def parse_cv(pdf_path: str) -> tuple[Profile, str]:
    """Return the structured profile and the raw extracted text."""
    document = extract_document(pdf_path)
    uris = [annotation.uri for annotation in document.annotations]
    return structure_profile(document.text, uris, document), document.text
