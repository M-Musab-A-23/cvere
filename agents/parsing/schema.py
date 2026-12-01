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


class Experience(BaseModel):
    title: str | None = None
    organization: str | None = None
    start: str | None = None
    end: str | None = None
    description: str | None = None
    source_text: str | None = None
    page: int | None = None


class Project(BaseModel):
    name: str | None = None
    description: str | None = None
    technologies: list[str] = Field(default_factory=list)
    link: str | None = None
    source_text: str | None = None
    page: int | None = None


class Publication(BaseModel):
    title: str | None = None
    venue: str | None = None
    year: str | None = None
    link: str | None = None
    source_text: str | None = None
    page: int | None = None


class Certification(BaseModel):
    name: str | None = None
    issuer: str | None = None
    date: str | None = None
    credential_id: str | None = None
    link: str | None = None
    source_text: str | None = None
    page: int | None = None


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
    # Human-readable notes about what the parser could not read. Never a substitute for a field.
    warnings: list[str] = Field(default_factory=list)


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
