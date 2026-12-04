"""Structured candidate profile. Every field is optional or defaults to empty."""

from typing import Literal

from pydantic import BaseModel, Field

LinkKind = Literal[
    "code_repository", "portfolio", "publication", "certificate", "linkedin", "other"
]


class Link(BaseModel):
    url: str | None = None
    kind: LinkKind = "other"
    status: Literal["ok", "blocked"] = "ok"  # "blocked" links must not be fetched by M5
    source: Literal["cv", "form"] = "cv"  # "form" when the candidate typed it into the application
    # Where the link sat in the CV: the short label before it ("Portfolio"), the text it was
    # drawn over when the PDF carries a real hyperlink, and the page it was found on.
    label: str | None = None
    anchor: str | None = None
    page: int | None = None


class Education(BaseModel):
    institution: str | None = None
    degree: str | None = None
    field: str | None = None
    start: str | None = None
    end: str | None = None
    grade: str | None = None
    # The CV text this entry was read from, and the page it appeared on.
    source_text: str | None = None
    page: int | None = None
    # Program-owned provenance. `span` is [start, end) into the parse's clean_text, so a claim
    # can be shown highlighted in the CV it came from; `origin` says which reader found the
    # entry: the deterministic rules, the model, or both independently.
    span: list[int] | None = None
    origin: Literal["rules", "model", "both"] | None = None
    # Program-owned, never filled by the model: the dates in ISO form ("2021-03" or "2021") and
    # whether the entry is ongoing, computed from the written dates by normalise.py.
    start_iso: str | None = None
    end_iso: str | None = None
    is_current: bool | None = None
    # The listed institution's canonical name ("NUST SEECS" -> National University of Sciences
    # and Technology), or None when the institution is not in the gazetteer.
    institution_canonical: str | None = None


class Experience(BaseModel):
    title: str | None = None
    organization: str | None = None
    start: str | None = None
    end: str | None = None
    description: str | None = None
    source_text: str | None = None
    page: int | None = None
    # Program-owned provenance. `span` is [start, end) into the parse's clean_text, so a claim
    # can be shown highlighted in the CV it came from; `origin` says which reader found the
    # entry: the deterministic rules, the model, or both independently.
    span: list[int] | None = None
    origin: Literal["rules", "model", "both"] | None = None
    # Program-owned, never filled by the model: the dates in ISO form ("2021-03" or "2021") and
    # whether the entry is ongoing, computed from the written dates by normalise.py.
    start_iso: str | None = None
    end_iso: str | None = None
    is_current: bool | None = None


class Project(BaseModel):
    name: str | None = None
    description: str | None = None
    technologies: list[str] = Field(default_factory=list)
    link: str | None = None
    source_text: str | None = None
    page: int | None = None
    # Program-owned provenance. `span` is [start, end) into the parse's clean_text, so a claim
    # can be shown highlighted in the CV it came from; `origin` says which reader found the
    # entry: the deterministic rules, the model, or both independently.
    span: list[int] | None = None
    origin: Literal["rules", "model", "both"] | None = None


class Publication(BaseModel):
    title: str | None = None
    venue: str | None = None
    year: str | None = None
    link: str | None = None
    source_text: str | None = None
    page: int | None = None
    # Program-owned provenance. `span` is [start, end) into the parse's clean_text, so a claim
    # can be shown highlighted in the CV it came from; `origin` says which reader found the
    # entry: the deterministic rules, the model, or both independently.
    span: list[int] | None = None
    origin: Literal["rules", "model", "both"] | None = None


class Certification(BaseModel):
    name: str | None = None
    issuer: str | None = None
    date: str | None = None
    credential_id: str | None = None
    link: str | None = None
    source_text: str | None = None
    page: int | None = None
    # Program-owned provenance. `span` is [start, end) into the parse's clean_text, so a claim
    # can be shown highlighted in the CV it came from; `origin` says which reader found the
    # entry: the deterministic rules, the model, or both independently.
    span: list[int] | None = None
    origin: Literal["rules", "model", "both"] | None = None
    date_iso: str | None = None  # program-owned


class CareerBreak(BaseModel):
    """A period without work or study. Program-owned: never filled by the model.

    `stated` is True when the CV names the break ("Career break, 2020 - 2021") and False when it
    is inferred from the dates of the other entries. The reason the candidate gave stays only in
    `source_text`; it is never turned into a claim, scored or shown to the section agents, so a
    break for caring, health or parental leave cannot lower a score (M9 checks this).
    """

    start: str | None = None
    end: str | None = None
    start_iso: str | None = None
    end_iso: str | None = None
    months: int | None = None
    stated: bool = False
    source_text: str | None = None
    page: int | None = None
    span: list[int] | None = None


class Profile(BaseModel):
    name: str | None = None
    email: str | None = None
    phone: str | None = None
    location: str | None = None
    headline: str | None = None
    summary: str | None = None
    education: list[Education] = Field(default_factory=list)
    experience: list[Experience] = Field(default_factory=list)
    projects: list[Project] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    publications: list[Publication] = Field(default_factory=list)
    certifications: list[Certification] = Field(default_factory=list)
    awards: list[str] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=list)
    interests: list[str] = Field(default_factory=list)
    links: list[Link] = Field(default_factory=list)
    # Program-owned: the skills under one canonical spelling each, in the order written.
    skills_normalised: list[str] = Field(default_factory=list)
    # Program-owned: sections the profile has no field for ("Volunteering", "Leadership",
    # "Research Grants"), by their heading, line by line, so nothing the candidate wrote is lost.
    extra_sections: dict[str, list[str]] = Field(default_factory=dict)
    # Program-owned: the candidate's account on each platform their links name ("github":
    # "hamzatariq"), for M5's identity checks. Left out when the links disagree.
    identities: dict[str, str] = Field(default_factory=dict)
    # Program-owned: stated and inferred breaks between entries, for M9's fairness checks.
    career_breaks: list[CareerBreak] = Field(default_factory=list)
    # Human-readable notes about what the parser could not read. Never a substitute for a field.
    warnings: list[str] = Field(default_factory=list)


# Fields the program computes. They are removed from the schema the model sees and from every
# model answer, so the model can neither fill nor overwrite them.
PROGRAM_FIELDS = frozenset(
    {
        "links",
        "warnings",
        "start_iso",
        "end_iso",
        "is_current",
        "institution_canonical",
        "date_iso",
        "skills_normalised",
        "extra_sections",
        "identities",
        "career_breaks",
        "span",
        "origin",
    }
)


# ParseFlag is deliberately OUTSIDE the Profile schema the LLM fills. The model must never
# be able to produce flags; they come only from the deterministic security layer.
class ParseFlag(BaseModel):
    type: str
    severity: Literal["LOW", "MEDIUM", "HIGH"]
    snippet: str = Field(default="", max_length=300)
    page: int | None = None
    bbox: tuple[float, float, float, float] | None = None
    method: str = ""
    action_taken: str = ""
