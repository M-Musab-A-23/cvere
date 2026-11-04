"""Request and response shapes for the API."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .models import DEFAULT_SHORTLIST_TARGET, JobStatus, RubricSource, RubricStatus, UserRole


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    full_name: str
    role: UserRole
    is_active: bool
    must_change_password: bool
    created_at: datetime
    last_login_at: datetime | None


EmploymentType = Literal["full_time", "part_time", "internship", "contract"]


class JobCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1)
    department: str | None = Field(default=None, max_length=200)
    location: str | None = Field(default=None, max_length=200)
    employment_type: EmploymentType = "full_time"
    closes_at: date | None = None
    shortlist_target: int = Field(default=DEFAULT_SHORTLIST_TARGET, ge=1, le=50)


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    description: str
    department: str | None
    location: str | None
    employment_type: str
    status: JobStatus
    closes_at: date | None
    created_at: datetime
    published_at: datetime | None
    application_count: int
    shortlist_target: int = DEFAULT_SHORTLIST_TARGET

    @field_validator("shortlist_target", mode="before")
    @classmethod
    def _default_target(cls, value):
        return DEFAULT_SHORTLIST_TARGET if value is None else value


class QueueFields(BaseModel):
    """Where the application's or rubric's background work stands. `queue_position` is set only
    while the job is waiting (1 is next)."""

    job_status: str | None = None  # queued | running; null when nothing is waiting or running
    job_kind: str | None = None  # parse | verify | assess
    queue_position: int | None = None


class ApplicationOut(QueueFields):
    id: int
    job_id: int
    candidate_id: int
    stage: str
    consent_given: bool
    created_at: datetime | None = None
    parse_status: str  # parsed | partial | failed
    parse_error: str | None = None
    profile: dict | None = None  # parsed profile, without the raw CV text


class ApplicationRow(QueueFields):
    """One line of a job's application list for recruiters."""

    id: int
    candidate_name: str
    email: str
    created_at: datetime | None
    stage: str
    parse_status: str
    parse_error: str | None = None
    assessment_status: str | None = None  # pending | running | done | failed; null if none yet
    overall_fit: float | None = None
    coverage: float | None = None
    fit_adjusted: float | None = None
    flag_count: int = 0
    # off-mode applications show "skipped"; null if verification never ran for the application
    verification_status: str | None = None  # pending | running | done | failed | skipped
    verification_mode: str | None = None
    externally_supported: int = 0  # claims an outside source supported


class SubmittedApplicationOut(ApplicationOut):
    reference: str
    status_token: str  # shown once; only its hash is stored


class RubricActor(BaseModel):
    """Optional body for rubric actions; the actor defaults to the recruiter."""

    actor: str = Field(default="recruiter", min_length=1, max_length=200)


class RubricApprove(BaseModel):
    approved_by: str = Field(min_length=1, max_length=200)


class RubricEdit(BaseModel):
    dimensions: list[dict]
    notes: list[str] = Field(default_factory=list)
    edited_by: str = Field(default="recruiter", min_length=1, max_length=200)


class RubricStarted(BaseModel):
    id: int
    job_id: int
    version: int
    status: RubricStatus
    job_status: str | None = None
    queue_position: int | None = None


class RubricSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    version: int
    status: RubricStatus
    source: RubricSource | None
    created_at: datetime
    job_status: str | None = None  # queued | running while the draft is being generated
    queue_position: int | None = None


class RubricOut(RubricSummary):
    job_id: int
    dimensions: list[dict]
    notes: list[str]
    warnings: list[str]
    error: str | None
    approved_at: datetime | None
    approved_by: str | None
    is_current: bool  # the highest approved version of the job


class AssessmentStarted(BaseModel):
    status: str
    rubric_version: int


class DecisionBody(BaseModel):
    decided_by: str = Field(max_length=200)
    reason: str | None = Field(default=None, max_length=2000)

    @field_validator("decided_by")
    @classmethod
    def _named(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Say who is making this decision")
        return value


class BulkDecisionBody(DecisionBody):
    application_ids: list[int] = Field(min_length=1, max_length=500)
    decision: Literal["shortlist", "reject", "undo", "undo_reject"]


class DecisionOut(BaseModel):
    application_id: int
    decision: str
    stage: str
    snapshot_id: int | None
    suggested: bool | None


class BulkDecisionOut(BaseModel):
    decided: list[DecisionOut]


class RankingRefreshStarted(BaseModel):
    status: str


class IdentityOut(BaseModel):
    name: str
    email: str
    phone: str | None = None


class EvidenceOut(BaseModel):
    id: int
    claim_id: str | None
    section: str | None
    text: str
    source: str | None
    verdict: str
    confidence: float | None
    reason: str | None
    verified_by: list[str] = []
    verifications: list[dict] = []
    externally_supported: bool = False
    notes: list[str] = Field(default_factory=list)


class DimensionScoreOut(BaseModel):
    dimension_key: str
    name: str
    weight: float
    must_have: bool
    level: int | None  # null means insufficient evidence
    confidence: float | None
    source: str
    rationales: dict[str, str]
    notes: list[str]
    must_have_gap: bool
    evidence: list[EvidenceOut]  # the cited claims, expanded


class AssessmentOut(BaseModel):
    status: str  # none | pending | running | done | failed
    error: str | None = None
    rubric_id: int | None = None
    rubric_version: int | None = None
    model: str | None = None
    mode: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    overall_fit: float | None = None
    coverage: float | None = None
    fit_adjusted: float | None = None
    flags: list[dict] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
    dimensions: list[DimensionScoreOut] = Field(default_factory=list)
    evidence: list[EvidenceOut] = Field(default_factory=list)


class VerificationStarted(BaseModel):
    status: str
    mode: str | None = None


class VerifiedClaimOut(BaseModel):
    claim_id: str
    kind: str
    section: str
    text: str
    verdict: str | None  # after merging with the CV-only verdict; null before the first assessment
    results: list[dict] = Field(default_factory=list)  # one per verifier that ran


class VerificationOut(BaseModel):
    status: str  # none | pending | running | done | failed | skipped
    mode: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    error: str | None = None
    counts: dict = Field(default_factory=dict)
    claims: list[VerifiedClaimOut] = Field(default_factory=list)
    requests: list[dict] = Field(default_factory=list)  # the outside requests of the latest run
