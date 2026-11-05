"""Database tables for the seven-stage hiring pipeline.

Stage 1 Job posting        -> Job, Rubric
Stage 2 Application        -> Candidate, Application, Profile
Stage 3 Screening          -> EvidenceRecord, DimensionScore
Stage 4 Shortlisting       -> RankingSnapshot, ShortlistDecision, Application.stage
Stage 5 Scheduling         -> JobInterviewer, InterviewStage, InterviewInvitation, InterviewSlot,
                              InterviewBooking
Stage 6 Interview          -> InterviewKit, Scorecard
Stage 7 Decision and offer -> Decision
Every stage                -> AuditLog
Fairness monitoring (M9)   -> DemographicResponse (never read by scoring; see backend/app/fairness)
"""

import enum
import json
from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from .db import Base

DEFAULT_SHORTLIST_TARGET = 5


def enum_column(enum_class: type[enum.Enum]) -> Enum:
    """A string column with a check constraint. Never a native database enum, so adding a value
    later is a migration of a constraint at most, never an ALTER TYPE (which PostgreSQL cannot
    always run inside a transaction). The length leaves room for longer values. The values are
    stored, not the member names (the same for every enum but AgeBand, whose values start with a
    digit)."""
    return Enum(
        enum_class,
        values_callable=lambda members: [m.value for m in members],
        native_enum=False,
        create_constraint=True,
        length=32,
        name=enum_class.__name__.lower(),
        validate_strings=True,
    )


class StringList(TypeDecorator):
    """A list of strings stored as JSON text. A plain string written before the column held a list
    (M4 stored "cv_internal") reads back as a one-item list."""

    impl = Text
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return None if value is None else json.dumps(list(value))

    def process_result_value(self, value, dialect):
        if value is None:
            return []
        try:
            loaded = json.loads(value)
        except ValueError:
            return [value]
        return loaded if isinstance(loaded, list) else [str(loaded)]


class JobStatus(str, enum.Enum):
    draft = "draft"
    open = "open"
    closed = "closed"


class ApplicationStage(str, enum.Enum):
    applied = "applied"
    screened = "screened"
    shortlisted = "shortlisted"
    interview_scheduled = "interview_scheduled"  # at least one interview booked (M7)
    interviewed = "interviewed"  # every scorecard of every invited stage submitted (M7)
    decided = "decided"  # not used since M8; kept so older rows stay valid
    rejected = "rejected"  # at shortlisting (M6), or after the interviews (M8)
    # M8: the decision after the interviews
    decision_pending = "decision_pending"  # an offer is proposed and waits for an admin
    offered = "offered"  # the offer is approved
    hired = "hired"  # the candidate accepted
    offer_declined = "offer_declined"
    on_hold = "on_hold"
    # the candidate deleted their application before a final decision (it is then anonymised)
    withdrawn = "withdrawn"


class Verdict(str, enum.Enum):
    unchecked = "unchecked"
    supported = "supported"
    partly_supported = "partly_supported"
    contradicted = "contradicted"
    unverifiable = "unverifiable"


class SourceType(str, enum.Enum):
    cv_span = "cv_span"
    linked_work = "linked_work"
    certificate = "certificate"
    scorecard = "scorecard"


class DecisionOutcome(str, enum.Enum):
    offer = "offer"
    reject = "reject"
    hold = "hold"


class DecisionStatus(str, enum.Enum):
    proposed = "proposed"  # an offer waiting for an admin's approval
    approved = "approved"  # an offer an admin approved
    returned = "returned"  # an offer an admin sent back
    final = "final"  # a rejection or a hold


# ---------- users and sessions ----------
class UserRole(str, enum.Enum):
    admin = "admin"
    recruiter = "recruiter"
    interviewer = "interviewer"


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    # Always stored in lower case, so the unique constraint is case-insensitive.
    email: Mapped[str] = mapped_column(String(320), unique=True)
    full_name: Mapped[str] = mapped_column(String(200))
    role: Mapped[UserRole] = mapped_column(enum_column(UserRole))
    password_hash: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # Set for a password an admin chose or generated: it must be changed at the first login.
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    sessions: Mapped[list["UserSession"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )

    @validates("email")
    def _lower_email(self, _key: str, value: str) -> str:
        return value.strip().lower()


class UserSession(Base):
    """A login. The browser holds a random token in a cookie; only its SHA-256 is stored."""

    __tablename__ = "sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime)
    user_agent: Mapped[str | None] = mapped_column(String(300), nullable=True)

    user: Mapped[User] = relationship(back_populates="sessions")


# ---------- Stage 1: job posting ----------
class Job(Base):
    __tablename__ = "jobs"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    department: Mapped[str | None] = mapped_column(String(200), nullable=True)
    location: Mapped[str | None] = mapped_column(String(200), nullable=True)
    employment_type: Mapped[str] = mapped_column(String(20), default="full_time")
    status: Mapped[JobStatus] = mapped_column(enum_column(JobStatus), default=JobStatus.draft)
    closes_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    published_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # When the job was closed; the retention period of its applications counts from here.
    closed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # How many candidates the ranking suggests to shortlist (M6). Null on rows made before M6
    # means the default; read it through `shortlist_goal`.
    shortlist_target: Mapped[int | None] = mapped_column(Integer, default=5, nullable=True)

    rubrics: Mapped[list["Rubric"]] = relationship(
        back_populates="job", cascade="all, delete-orphan"
    )
    applications: Mapped[list["Application"]] = relationship(back_populates="job")
    interviewer_links: Mapped[list["JobInterviewer"]] = relationship(
        back_populates="job", cascade="all, delete-orphan"
    )

    @property
    def interviewer_ids(self) -> set[int]:
        return {link.user_id for link in self.interviewer_links}

    @property
    def application_count(self) -> int:
        return len(self.applications)

    @property
    def shortlist_goal(self) -> int:
        return DEFAULT_SHORTLIST_TARGET if self.shortlist_target is None else self.shortlist_target


class JobInterviewer(Base):
    """An interviewer assigned to a job (M7). Interviewers see only the jobs they are assigned to,
    and of those only the candidates in the interview stages."""

    __tablename__ = "job_interviewers"
    __table_args__ = (
        UniqueConstraint("job_id", "user_id", name="uq_job_interviewers_job_id_user_id"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    assigned_by: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    job: Mapped[Job] = relationship(back_populates="interviewer_links")
    user: Mapped[User] = relationship()


class InterviewStage(Base):
    """One interview in a job's plan (M7), such as "Technical" or "Team fit". It covers some of
    the rubric's dimensions and has the interviewers who sit on it (all of them score every
    interview of the stage)."""

    __tablename__ = "interview_stages"
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    position: Mapped[int] = mapped_column(Integer, default=1)
    duration_minutes: Mapped[int] = mapped_column(Integer)
    # rubric dimension keys this stage assesses, at least one
    dimension_keys: Mapped[list] = mapped_column(StringList, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    job: Mapped[Job] = relationship()
    interviewer_links: Mapped[list["InterviewStageInterviewer"]] = relationship(
        back_populates="stage", cascade="all, delete-orphan"
    )

    @property
    def interviewer_ids(self) -> set[int]:
        return {link.user_id for link in self.interviewer_links}


class InterviewStageInterviewer(Base):
    __tablename__ = "interview_stage_interviewers"
    __table_args__ = (
        UniqueConstraint(
            "stage_id", "user_id", name="uq_interview_stage_interviewers_stage_id_user_id"
        ),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    stage_id: Mapped[int] = mapped_column(ForeignKey("interview_stages.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)

    stage: Mapped[InterviewStage] = relationship(back_populates="interviewer_links")
    user: Mapped[User] = relationship()


class RubricStatus(str, enum.Enum):
    generating = "generating"
    draft = "draft"
    approved = "approved"
    failed = "failed"


class RubricSource(str, enum.Enum):
    llm = "llm"
    fallback = "fallback"
    manual = "manual"


class Rubric(Base):
    """One version of the scoring rubric for a job.

    Scoring uses the current rubric: the highest approved version. Approved versions never change;
    editing one creates a new draft version.
    """

    __tablename__ = "rubrics"
    __table_args__ = (UniqueConstraint("job_id", "version", name="uq_rubrics_job_id_version"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"))
    version: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[RubricStatus] = mapped_column(
        enum_column(RubricStatus), default=RubricStatus.generating
    )
    source: Mapped[RubricSource | None] = mapped_column(enum_column(RubricSource), nullable=True)
    # list of agents.rubric.schema.Dimension, as dicts
    dimensions: Mapped[list] = mapped_column(JSON, default=list)
    notes: Mapped[list] = mapped_column(JSON, default=list)
    warnings: Mapped[list] = mapped_column(JSON, default=list)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    approved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    approved_by: Mapped[str | None] = mapped_column(String(200), nullable=True)

    job: Mapped[Job] = relationship(back_populates="rubrics")


# ---------- Stage 2: application ----------
class Candidate(Base):
    __tablename__ = "candidates"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(320), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    applications: Mapped[list["Application"]] = relationship(back_populates="candidate")


class Application(Base):
    __tablename__ = "applications"
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"))
    candidate_id: Mapped[int] = mapped_column(ForeignKey("candidates.id"))
    cv_path: Mapped[str] = mapped_column(String(500))
    consent_given: Mapped[bool] = mapped_column(Boolean, default=False)
    consent_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    consent_version: Mapped[str | None] = mapped_column(String(20), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    # links typed into the application form: [{"url", "kind", "source": "form"}]
    form_links: Mapped[list] = mapped_column(JSON, default=list)
    # SHA-256 of the status token; the raw token is shown to the candidate once
    status_token_hash: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    stage: Mapped[ApplicationStage] = mapped_column(
        enum_column(ApplicationStage), default=ApplicationStage.applied
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )
    # Set once the personal data has been removed (backend/app/retention_service.py), with why:
    # "retention" (the daily sweep), "candidate" (the candidate deleted it) or "archived" (an
    # admin archived a hired candidate's application).
    anonymised_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    anonymised_reason: Mapped[str | None] = mapped_column(String(20), nullable=True)

    job: Mapped[Job] = relationship(back_populates="applications")
    candidate: Mapped[Candidate] = relationship(back_populates="applications")
    profile: Mapped["Profile | None"] = relationship(back_populates="application", uselist=False)
    evidence: Mapped[list["EvidenceRecord"]] = relationship(back_populates="application")
    scores: Mapped[list["DimensionScore"]] = relationship(back_populates="application")
    assessment: Mapped["Assessment | None"] = relationship(
        back_populates="application", uselist=False
    )
    verification: Mapped["Verification | None"] = relationship(
        back_populates="application", uselist=False
    )
    invitations: Mapped[list["InterviewInvitation"]] = relationship(
        back_populates="application", order_by="InterviewInvitation.id"
    )
    decisions: Mapped[list["Decision"]] = relationship(viewonly=True, order_by="Decision.id")


class Profile(Base):
    """Structured profile parsed from the CV, plus the links it contains."""

    __tablename__ = "profiles"
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id"), unique=True)
    data: Mapped[dict] = mapped_column(JSON)
    links: Mapped[list] = mapped_column(JSON, default=list)

    application: Mapped[Application] = relationship(back_populates="profile")


# ---------- Stage 3: screening ----------
class AssessmentStatus(str, enum.Enum):
    pending = "pending"
    running = "running"
    done = "done"
    failed = "failed"


class Assessment(Base):
    """One run of the section agents over an application. A re-assessment reuses the row and
    replaces the evidence and scores; the audit log keeps the history."""

    __tablename__ = "assessments"
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id"), unique=True)
    status: Mapped[AssessmentStatus] = mapped_column(
        enum_column(AssessmentStatus), default=AssessmentStatus.pending
    )
    rubric_id: Mapped[int] = mapped_column(ForeignKey("rubrics.id"))
    rubric_version: Mapped[int] = mapped_column(Integer)
    model: Mapped[str | None] = mapped_column(String(200), nullable=True)
    # How levels were derived: holistic | checklist | hybrid (see agents.assessment.assess)
    mode: Mapped[str | None] = mapped_column(String(20), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Weighted mean of the scored dimensions' levels, and the share of rubric weight that was
    # scored. M6 refines both; neither is hidden when coverage is low.
    overall_fit: Mapped[float | None] = mapped_column(Float, nullable=True)
    coverage: Mapped[float | None] = mapped_column(Float, nullable=True)
    # 0-100; unscored dimensions count as 0, so evidence is rewarded instead of ignored.
    fit_adjusted: Mapped[float | None] = mapped_column(Float, nullable=True)
    # [{"type", "detail", ...}]: signals for the recruiter, never automatic rejections
    flags: Mapped[list] = mapped_column(JSON, default=list)
    notes: Mapped[list] = mapped_column(JSON, default=list)

    application: Mapped[Application] = relationship(back_populates="assessment")


class VerificationStatus(str, enum.Enum):
    pending = "pending"
    running = "running"
    done = "done"
    failed = "failed"
    skipped = "skipped"  # verification is switched off


class Verification(Base):
    """The external checks of one application's claims (M5). A re-verification reuses the row.
    The assessment merges `results` with the CV-only verdicts; the request log is in the audit
    log."""

    __tablename__ = "verifications"
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id"), unique=True)
    status: Mapped[VerificationStatus] = mapped_column(
        enum_column(VerificationStatus), default=VerificationStatus.pending
    )
    mode: Mapped[str | None] = mapped_column(String(20), nullable=True)  # off | offline | online
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    # checks by verdict, plus "checks" and "externally_supported" (claims an outside source backed)
    counts: Mapped[dict] = mapped_column(JSON, default=dict)
    # claim id -> [VerificationResult as dict]
    results: Mapped[dict] = mapped_column(JSON, default=dict)

    application: Mapped[Application] = relationship(back_populates="verification")


class EvidenceRecord(Base):
    """One finding in the common form every agent and stage uses.

    M4 writes one record per CV claim, with the verdict from internal corroboration. M5 merges the
    results of the verifiers into it and lists every source in `verified_by` and `verifications`.
    """

    __tablename__ = "evidence_records"
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id"), index=True)
    claim: Mapped[str] = mapped_column(Text)
    source_type: Mapped[SourceType] = mapped_column(enum_column(SourceType))
    source_ref: Mapped[str] = mapped_column(Text)
    verdict: Mapped[Verdict] = mapped_column(enum_column(Verdict), default=Verdict.unchecked)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    produced_by: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    # added in M4
    claim_id: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )  # "exp-0", "skill-python"
    section: Mapped[str | None] = mapped_column(String(50), nullable=True)
    source: Mapped[str | None] = mapped_column(String(20), nullable=True)  # "cv" or "form"
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Everyone who looked at the claim: "cv_internal", then each verifier that ran (M5).
    verified_by: Mapped[list] = mapped_column(StringList, default=list, nullable=True)
    # One dict per verifier result: verifier, verdict, confidence, reason, evidence, checked_at.
    verifications: Mapped[list] = mapped_column(JSON, default=list, nullable=True)
    refs: Mapped[list] = mapped_column(JSON, default=list)  # ids of related link claims
    notes: Mapped[list] = mapped_column(JSON, default=list)

    application: Mapped[Application] = relationship(back_populates="evidence")


class DimensionScore(Base):
    """The level for one rubric dimension. `level` is 1 to 5, or null for "insufficient
    evidence", which is not the same as level 1. `citations` are claim ids (EvidenceRecord.claim_id)
    of the same application; a level is never stored without at least one."""

    __tablename__ = "dimension_scores"
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id"), index=True)
    rubric_id: Mapped[int] = mapped_column(ForeignKey("rubrics.id"))
    dimension: Mapped[str] = mapped_column(String(200))  # the rubric dimension key
    name: Mapped[str] = mapped_column(String(200), default="")
    weight: Mapped[float] = mapped_column(Float, default=0.0)
    must_have: Mapped[bool] = mapped_column(Boolean, default=False)
    level: Mapped[int | None] = mapped_column(Integer, nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    citations: Mapped[list] = mapped_column(JSON, default=list)
    rationales: Mapped[dict] = mapped_column(JSON, default=dict)  # section -> short rationale
    source: Mapped[str] = mapped_column(String(20), default="llm")  # "llm" or "fallback"
    notes: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    application: Mapped[Application] = relationship(back_populates="scores")


# ---------- Stage 4: ranking and shortlisting ----------
class RankingSnapshot(Base):
    """The ranked, explained list of a job's candidates at one moment. Snapshots are kept; the
    latest is current. Decisions point at the snapshot the recruiter was looking at."""

    __tablename__ = "ranking_snapshots"
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    rubric_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    mode: Mapped[str | None] = mapped_column(String(20), nullable=True)
    shortlist_target: Mapped[int | None] = mapped_column(Integer, nullable=True)
    trigger: Mapped[str | None] = mapped_column(String(50), nullable=True)
    # ranked list: agents.ranking.rank.rank_candidates output, best first
    items: Mapped[list] = mapped_column(JSON, default=list)
    suggested_ids: Mapped[list] = mapped_column(JSON, default=list)
    config: Mapped[dict] = mapped_column(JSON, default=dict)


class ShortlistDecision(Base):
    """One recruiter decision on one application. History is never edited; an undo is a new row."""

    __tablename__ = "shortlist_decisions"
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id"), index=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"), index=True)
    decision: Mapped[str] = mapped_column(String(20))  # shortlist | reject | undo | undo_reject
    decided_by: Mapped[str] = mapped_column(String(200))
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    snapshot_id: Mapped[int | None] = mapped_column(
        ForeignKey("ranking_snapshots.id"), nullable=True
    )
    suggested: Mapped[bool | None] = mapped_column(Boolean, nullable=True)  # was it suggested?
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


# ---------- Stages 5 and 6: scheduling and interview ----------
class InterviewInvitation(Base):
    """A shortlisted candidate invited to one interview stage (M7). The candidate books a slot of
    the stage from their status page. `token_hash` is the SHA-256 of the link in the latest
    invitation message; the candidate's original status link works as well."""

    __tablename__ = "interview_invitations"
    __table_args__ = (
        UniqueConstraint(
            "application_id", "stage_id", name="uq_interview_invitations_application_id_stage_id"
        ),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id"), index=True)
    stage_id: Mapped[int] = mapped_column(ForeignKey("interview_stages.id"), index=True)
    invited_by: Mapped[str] = mapped_column(String(200))
    token_hash: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    # The candidate may reschedule once; recruiters any number of times.
    candidate_reschedules: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    application: Mapped[Application] = relationship(back_populates="invitations")
    stage: Mapped[InterviewStage] = relationship()


class KitStatus(str, enum.Enum):
    generating = "generating"
    ready = "ready"
    failed = "failed"


class InterviewKit(Base):
    """One version of the questions for one candidate and stage. A regeneration or an edit adds a
    version; the scorecard records the version the interviewer used."""

    __tablename__ = "interview_kits"
    __table_args__ = (
        UniqueConstraint(
            "application_id",
            "stage_id",
            "version",
            name="uq_interview_kits_application_id_stage_id_version",
        ),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id"), index=True)
    stage_id: Mapped[int] = mapped_column(ForeignKey("interview_stages.id"), index=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[KitStatus] = mapped_column(enum_column(KitStatus), default=KitStatus.generating)
    source: Mapped[str | None] = mapped_column(String(20), nullable=True)  # llm|fallback|edited
    # [{"key", "name", "anchors", "questions": [{"id", "text", "purpose", "claim_id",
    #   "claim_text", "strong_answer", "source"}]}]
    dimensions: Mapped[list] = mapped_column(JSON, default=list)
    notes: Mapped[list] = mapped_column(JSON, default=list)
    dropped: Mapped[list] = mapped_column(JSON, default=list)  # questions the lint removed
    model: Mapped[str | None] = mapped_column(String(200), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_by: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # The assessment and verification the questions were written from. A later re-assessment or
    # re-verification makes the kit out of date (interview_service.kit_is_stale).
    assessment_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    assessment_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    verification_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class InterviewSlot(Base):
    """Time an interviewer offers for one stage, in UTC. A slot holds one interview."""

    __tablename__ = "interview_slots"
    __table_args__ = (Index("ix_interview_slots_stage_id_starts_at", "stage_id", "starts_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    stage_id: Mapped[int] = mapped_column(ForeignKey("interview_stages.id"))
    interviewer_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    starts_at: Mapped[datetime] = mapped_column(DateTime)  # naive UTC
    ends_at: Mapped[datetime] = mapped_column(DateTime)  # naive UTC
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    stage: Mapped[InterviewStage] = relationship()
    interviewer: Mapped[User] = relationship()


class BookingStatus(str, enum.Enum):
    booked = "booked"
    rescheduled = "rescheduled"  # replaced by a later booking
    cancelled = "cancelled"


class InterviewBooking(Base):
    """A candidate's interview in one slot. Rows are never deleted: a reschedule or a
    cancellation ends the row and a reschedule adds a new one.

    One booking per slot is guaranteed by the database: `active_slot_id` is the slot while the
    booking is live and null once it ends, and it is unique (nulls never clash). `active_key`
    does the same for one live booking per candidate and stage."""

    __tablename__ = "interview_bookings"
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id"), index=True)
    stage_id: Mapped[int] = mapped_column(ForeignKey("interview_stages.id"), index=True)
    invitation_id: Mapped[int] = mapped_column(ForeignKey("interview_invitations.id"))
    slot_id: Mapped[int] = mapped_column(ForeignKey("interview_slots.id"), index=True)
    active_slot_id: Mapped[int | None] = mapped_column(
        ForeignKey("interview_slots.id"), unique=True, nullable=True
    )
    active_key: Mapped[str | None] = mapped_column(String(40), unique=True, nullable=True)
    status: Mapped[BookingStatus] = mapped_column(
        enum_column(BookingStatus), default=BookingStatus.booked
    )
    # The interviewers on the stage when it was booked: each of them submits a scorecard.
    panel_ids: Mapped[list] = mapped_column(JSON, default=list)
    starts_at: Mapped[datetime] = mapped_column(DateTime)  # copied from the slot, naive UTC
    ends_at: Mapped[datetime] = mapped_column(DateTime)
    booked_by: Mapped[str] = mapped_column(String(200))  # "candidate" or a recruiter's name
    created_at: Mapped[datetime] = mapped_column(DateTime)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    ended_by: Mapped[str | None] = mapped_column(String(200), nullable=True)
    end_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    replaced_by_id: Mapped[int | None] = mapped_column(Integer, nullable=True)

    application: Mapped[Application] = relationship()
    stage: Mapped[InterviewStage] = relationship()
    slot: Mapped[InterviewSlot] = relationship(foreign_keys=[slot_id])

    @property
    def is_live(self) -> bool:
        return self.status == BookingStatus.booked


class ScorecardStatus(str, enum.Enum):
    draft = "draft"
    submitted = "submitted"


RECOMMENDATIONS = ("strong_no", "no", "yes", "strong_yes")


class Scorecard(Base):
    """One interviewer's independent assessment of one booked interview (M7). Kept beside the
    CV-based assessment and never merged into it.

    `ratings` maps each dimension the stage covers to {"level": 1-5 or null, "not_assessed":
    bool, "notes": str}. A submitted scorecard is locked; an admin can unlock it with a reason."""

    __tablename__ = "scorecards"
    __table_args__ = (
        UniqueConstraint(
            "booking_id", "interviewer_id", name="uq_scorecards_booking_id_interviewer_id"
        ),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("interview_bookings.id"), index=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id"), index=True)
    stage_id: Mapped[int] = mapped_column(ForeignKey("interview_stages.id"))
    interviewer_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    status: Mapped[ScorecardStatus] = mapped_column(
        enum_column(ScorecardStatus), default=ScorecardStatus.draft
    )
    ratings: Mapped[dict] = mapped_column(JSON, default=dict)
    recommendation: Mapped[str | None] = mapped_column(String(20), nullable=True)
    summary: Mapped[str] = mapped_column(Text, default="")
    # the kit version the interviewer had open when they submitted
    kit_id: Mapped[int | None] = mapped_column(ForeignKey("interview_kits.id"), nullable=True)
    kit_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # protected-attribute terms found in the notes or summary at submission
    lint_warnings: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    updated_at: Mapped[datetime] = mapped_column(DateTime)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    unlocked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    unlocked_by: Mapped[str | None] = mapped_column(String(200), nullable=True)
    unlock_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    interviewer: Mapped[User] = relationship()
    booking: Mapped[InterviewBooking] = relationship()


# ---------- Stage 7: decision ----------
class Decision(Base):
    """A decision on an interviewed candidate (M8). A rejection or a hold is final at once; an
    offer is proposed by one person and approved or returned by an admin who is another person.
    An application can have several over time (a hold, then an offer; a returned offer, then a
    new one); the latest decides what the stage is. `packet` is the decision packet as the
    decider saw it."""

    __tablename__ = "decisions"
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id"), index=True)
    outcome: Mapped[DecisionOutcome] = mapped_column(enum_column(DecisionOutcome))
    reason: Mapped[str] = mapped_column(Text)
    proposed_by: Mapped[str] = mapped_column(String(200))
    proposed_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    proposed_at: Mapped[datetime] = mapped_column(DateTime)
    packet: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[DecisionStatus] = mapped_column(enum_column(DecisionStatus))
    # the decision goes against what most interviewers recommended
    against_panel: Mapped[bool] = mapped_column(Boolean, default=False)
    approved_by: Mapped[str | None] = mapped_column(String(200), nullable=True)
    approved_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    approval_note: Mapped[str | None] = mapped_column(Text, nullable=True)


class OfferStatus(str, enum.Enum):
    sent = "sent"
    accepted = "accepted"
    declined = "declined"
    withdrawn = "withdrawn"
    expired = "expired"


class Offer(Base):
    """The offer made after an approved offer decision (M8), with its letter. The letter text and
    the PDF are made when the offer is sent and never change; `token_hash` is the SHA-256 of the
    link in the offer message (the candidate's original status link works as well)."""

    __tablename__ = "offers"
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id"), index=True)
    decision_id: Mapped[int] = mapped_column(ForeignKey("decisions.id"), unique=True)
    job_title: Mapped[str] = mapped_column(String(200))
    start_date: Mapped[date] = mapped_column(Date)
    employment_type: Mapped[str] = mapped_column(String(100))
    location: Mapped[str | None] = mapped_column(String(200), nullable=True)
    compensation_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    response_deadline: Mapped[datetime] = mapped_column(DateTime)  # naive UTC
    status: Mapped[OfferStatus] = mapped_column(enum_column(OfferStatus))
    letter_text: Mapped[str] = mapped_column(Text)
    letter_path: Mapped[str] = mapped_column(String(500))
    token_hash: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    created_by: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime)
    responded_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    decline_reason: Mapped[str | None] = mapped_column(String(100), nullable=True)
    withdrawn_by: Mapped[str | None] = mapped_column(String(200), nullable=True)
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    withdraw_reason: Mapped[str | None] = mapped_column(Text, nullable=True)


class FeedbackStatus(str, enum.Enum):
    draft = "draft"  # prepared or edited; the candidate sees nothing
    approved = "approved"  # a recruiter approved it; it is on the status page


class CandidateFeedback(Base):
    """Feedback for a candidate rejected after the interviews (M8): two strengths and two
    development areas, generated from the decision packet and edited by a recruiter. Shown on the
    status page only once approved; an edit sends it back to draft."""

    __tablename__ = "candidate_feedback"
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id"), unique=True)
    decision_id: Mapped[int] = mapped_column(ForeignKey("decisions.id"))
    # [{"dimension_key", "name", "text"}]
    strengths: Mapped[list] = mapped_column(JSON, default=list)
    development: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[FeedbackStatus] = mapped_column(
        enum_column(FeedbackStatus), default=FeedbackStatus.draft
    )
    edited: Mapped[bool] = mapped_column(Boolean, default=False)
    prepared_by: Mapped[str] = mapped_column(String(200))
    prepared_at: Mapped[datetime] = mapped_column(DateTime)
    approved_by: Mapped[str | None] = mapped_column(String(200), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class ReviewStatus(str, enum.Enum):
    open = "open"
    resolved = "resolved"


class ReviewOutcome(str, enum.Enum):
    upheld = "upheld"
    changed = "changed"


class ReviewRequest(Base):
    """A candidate's request for a person to review the decision on their application (M8).
    One per application. A resolution needs a response, which the candidate sees; "changed"
    reopens the application so that a new decision can be made through the normal flow."""

    __tablename__ = "review_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id"), unique=True)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[ReviewStatus] = mapped_column(
        enum_column(ReviewStatus), default=ReviewStatus.open
    )
    created_at: Mapped[datetime] = mapped_column(DateTime)
    resolved_by: Mapped[str | None] = mapped_column(String(200), nullable=True)
    resolved_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    outcome: Mapped[ReviewOutcome | None] = mapped_column(enum_column(ReviewOutcome), nullable=True)
    response: Mapped[str | None] = mapped_column(Text, nullable=True)


# ---------- fairness monitoring (M9) ----------
PREFER_NOT = "prefer_not"


class Gender(str, enum.Enum):
    woman = "woman"
    man = "man"
    non_binary = "non_binary"
    self_describe = "self_describe"  # only the category is stored, never the description
    prefer_not = "prefer_not"


class AgeBand(str, enum.Enum):
    under_25 = "under_25"
    from_25_to_34 = "25_34"
    from_35_to_44 = "35_44"
    from_45 = "45_plus"
    prefer_not = "prefer_not"


class DisabilityAnswer(str, enum.Enum):
    yes = "yes"
    no = "no"
    prefer_not = "prefer_not"


class FirstGenerationAnswer(str, enum.Enum):
    yes = "yes"
    no = "no"
    prefer_not = "prefer_not"


class DemographicResponse(Base):
    """A candidate's voluntary answers to the self-identification questions (M9), given on the
    status page after applying. Every answer defaults to "prefer not to say".

    Kept apart from everything else on purpose: nothing that parses, scores, ranks, verifies,
    interviews or decides reads this table (tests/test_fairness_isolation.py fails if anything
    does), it is never shown per candidate to staff, and only backend/app/fairness turns it into
    aggregate statistics for admins, with groups under 10 people suppressed."""

    __tablename__ = "demographic_responses"
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id"), unique=True)
    gender: Mapped[Gender] = mapped_column(enum_column(Gender), default=Gender.prefer_not)
    age_band: Mapped[AgeBand] = mapped_column(enum_column(AgeBand), default=AgeBand.prefer_not)
    disability: Mapped[DisabilityAnswer] = mapped_column(
        enum_column(DisabilityAnswer), default=DisabilityAnswer.prefer_not
    )
    first_generation_graduate: Mapped[FirstGenerationAnswer] = mapped_column(
        enum_column(FirstGenerationAnswer), default=FirstGenerationAnswer.prefer_not
    )
    submitted_at: Mapped[datetime] = mapped_column(DateTime)


# ---------- recruiter notes ----------
class NoteVisibility(str, enum.Enum):
    team = "team"  # the only kind: notes are never shown to the candidate


class Note(Base):
    """A note a team member wrote about an application. Never shown to the candidate and never
    part of anything sent to the model."""

    __tablename__ = "notes"
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id"), index=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    body: Mapped[str] = mapped_column(Text)  # at most 2000 characters, checked by the API
    visibility: Mapped[NoteVisibility] = mapped_column(
        enum_column(NoteVisibility), default=NoteVisibility.team
    )
    created_at: Mapped[datetime] = mapped_column(DateTime)
    edited_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    author: Mapped[User] = relationship()


# ---------- every stage ----------
class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    # Display name of whoever acted: a user's full name, or "system" or "candidate".
    actor: Mapped[str] = mapped_column(String(200))
    # Set when a logged-in user acted. The email is kept so the entry stays readable if the user
    # is later renamed; a failed login records the email that was tried and no user id.
    actor_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    actor_email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    action: Mapped[str] = mapped_column(String(100))
    entity_type: Mapped[str] = mapped_column(String(100))
    entity_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


# ---------- background work ----------
class QueueKind(str, enum.Enum):
    parse = "parse"  # target: application id
    rubric = "rubric"  # target: rubric id
    verify = "verify"  # target: application id
    assess = "assess"  # target: application id
    rank = "rank"  # target: job id
    interview_kit = "interview_kit"  # target: interview kit id
    expire_offers = "expire_offers"  # target: 0; the daily check of offer deadlines (M8)
    retention_sweep = "retention_sweep"  # target: 0; the daily removal of expired personal data


class QueueStatus(str, enum.Enum):
    queued = "queued"
    running = "running"
    done = "done"
    failed = "failed"
    cancelled = "cancelled"


class QueueJob(Base):
    """One unit of background work. The table is the whole queue: workers take the queued row with
    the highest priority (oldest first), and a restart loses nothing."""

    __tablename__ = "queue_jobs"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[QueueKind] = mapped_column(enum_column(QueueKind))
    target_id: Mapped[int] = mapped_column(Integer)
    status: Mapped[QueueStatus] = mapped_column(
        enum_column(QueueStatus), default=QueueStatus.queued
    )
    priority: Mapped[int] = mapped_column(Integer, default=0)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=2)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Small extras a job needs, for instance why a ranking was requested.
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    __table_args__ = (Index("ix_queue_jobs_status_priority", "status", "priority", "id"),)
