"""Build the synthetic demo world for the G2 demonstration, without calling the model.

    python -m scripts.seed_demo --yes                                  # the DATABASE_URL in .env
    python -m scripts.seed_demo --yes --database-url sqlite:///./data/demo.db

The database must be migrated first (`alembic upgrade head`). The script refuses to run without
--yes, and refuses a database that has jobs that are not demo jobs unless --force is given too.
Running it again on a database that already has the demo does nothing. docs/demo-guide.md has
the walkthrough and how to reset the demo.

What it writes (scripts/demo_data.py has the people and their stories): three open jobs with
approved rubrics and an interview stage each, five demo users, and 25 synthetic candidates with
CVs, parsed profiles, claims, verification results and assessments, a ranking per job,
shortlisting decisions with reasons, interview invitations, kits, slots and bookings (past ones
with submitted scorecards, upcoming ones in the coming week), decisions, an accepted offer, an
offer waiting for approval, rejections with approved feedback, an open review request and
voluntary self-identification answers.

Everything goes through the app's own service functions, the way the API would do it, with the
clock set back so the history spreads over the last four weeks. The model is never called: the
assessments use fixed levels (cited against the CV's claims and aggregated by the real code),
interview kits use the template questions, and the online verification results are recorded
ones. Passwords are generated and written only to data/demo_credentials.txt.

Every record is marked as synthetic: job descriptions start with the marker, departments say
"(synthetic demo)", candidate emails use example.invalid, demo staff use demo.cvere.invalid, CVs
carry a banner, and assessments, kits and verification records say they come from this script.
"""

from __future__ import annotations

import argparse
import re
import secrets
import sys
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from fpdf import FPDF
from sqlalchemy import event, select
from sqlalchemy.orm import Session

from agents.assessment.agents import DimResult, SectionResult
from agents.assessment.aggregate import Evidence, aggregate
from agents.assessment.assess import AssessmentResult
from agents.assessment.claims import SECTIONS, extract_claims
from agents.assessment.corroborate import corroborate
from agents.interview.kit import fallback_kit
from agents.parsing.schema import Profile as ProfileSchema
from agents.rubric.generate import apply_lint
from agents.rubric.schema import RubricDraft
from agents.verification.base import VerificationResult
from agents.verification.dates import DateConsistencyVerifier
from agents.verification.merge import merge
from agents.verification.runner import count_results, make_context, run_verifiers
from backend.app import (
    assessment_service,
    auth,
    decision_service,
    feedback_service,
    interview_service,
    offer_service,
    queue_service,
    review_service,
    scheduling_service,
    scorecard_service,
    shortlist_service,
    verification_service,
)
from backend.app.audit import CANDIDATE, Actor, record
from backend.app.config import settings
from backend.app.fairness import self_id
from backend.app.models import (
    Application,
    ApplicationStage,
    Assessment,
    AssessmentStatus,
    AuditLog,
    Candidate,
    InterviewKit,
    InterviewStage,
    Job,
    Note,
    NoteVisibility,
    Profile,
    QueueJob,
    QueueKind,
    QueueStatus,
    Rubric,
    RubricSource,
    RubricStatus,
    User,
    UserRole,
)
from backend.app.parse_service import finish_parse
from backend.app.ranking_service import reference, refresh_ranking
from backend.app.routers.interview_plan import StageBody, create_stage
from backend.app.routers.interviewers import AssignBody, assign_interviewer
from backend.app.routers.jobs import create_job, publish_job
from backend.app.routers.public import hash_token
from backend.app.routers.rubrics import approve_rubric
from backend.app.schemas import JobCreate, RubricApprove

from . import demo_data as data

SEED_ACTOR = Actor("demo seed")
ZONE = ZoneInfo(scheduling_service.DEFAULT_ZONE)
DEMO_MODEL = "none (synthetic demo: levels set by scripts/seed_demo.py)"
SYNTHETIC_NOTE = "Synthetic demo assessment: levels were set by scripts/seed_demo.py; no model ran."
RECORDED_NOTE = "Synthetic demo record written by scripts/seed_demo.py; no request was made."
CV_BANNER = "SYNTHETIC DEMO CV - invented for the CVere G2 demo; this person does not exist."
CREDENTIALS = Path("data") / "demo_credentials.txt"


# ---------- the guard ----------
def is_demo_job(job: Job) -> bool:
    """A job written by this script or by scripts/seed_fairness_demo.py."""
    return "SYNTHETIC DEMO DATA" in (job.description or "")


def guard(db: Session, force: bool) -> str | None:
    """Why the script must not run on this database, or None."""
    others = [j for j in db.scalars(select(Job)) if not is_demo_job(j)]
    if others and not force:
        return (
            f"This database has {len(others)} job(s) that are not synthetic demo jobs. Seed a "
            "separate database (--database-url, see --help), or add --force to seed it anyway."
        )
    return None


def already_seeded(db: Session) -> list[Job]:
    return list(db.scalars(select(Job).where(Job.description.contains(data.MARKER))))


# ---------- the clock ----------
class Clock:
    """The time the services see while seeding: auth.now and the other `now` functions, and
    the created_at of every row added to the session."""

    def __init__(self, now: datetime):
        self.now = now
        self.today_local = now.replace(tzinfo=UTC).astimezone(ZONE).date()

    def day(self, offset: int) -> date:
        """The local date `offset` days from today."""
        return self.today_local + timedelta(days=offset)

    def weekday(self, n: int) -> date:
        """The n-th weekday after today (n > 0) or before it (n < 0); distinct n, distinct days."""
        moment, step = self.today_local, 1 if n > 0 else -1
        for _ in range(abs(n)):
            moment += timedelta(days=step)
            while moment.weekday() >= 5:
                moment += timedelta(days=step)
        return moment

    @staticmethod
    def utc(day: date, at: str) -> datetime:
        """Naive UTC for a local (Asia/Karachi) date and HH:MM."""
        hour, minute = map(int, at.split(":"))
        return datetime.combine(day, time(hour, minute), ZONE).astimezone(UTC).replace(tzinfo=None)

    def at(self, offset: int, at: str) -> datetime:
        return self.utc(self.day(offset), at)


@contextmanager
def clock_set_back(db: Session, clock: Clock):
    patched = [
        (auth, "now"),
        (assessment_service, "_now"),
        (verification_service, "_now"),
        (queue_service, "utcnow"),
    ]
    saved = [(module, name, getattr(module, name)) for module, name in patched]
    for module, name in patched:
        setattr(module, name, lambda: clock.now)

    def stamp(session, _context, _instances):
        for row in session.new:
            if hasattr(row, "created_at") and getattr(row, "created_at", None) is None:
                row.created_at = clock.now
            if isinstance(row, Application) and row.updated_at is None:
                row.updated_at = clock.now

    event.listen(db, "before_flush", stamp)
    try:
        yield
    finally:
        event.remove(db, "before_flush", stamp)
        for module, name, original in saved:
            setattr(module, name, original)


# ---------- state while seeding ----------
@dataclass
class World:
    clock: Clock
    users: dict[str, User] = field(default_factory=dict)
    passwords: dict[str, str] = field(default_factory=dict)
    jobs: dict[str, Job] = field(default_factory=dict)
    stages: dict[str, InterviewStage] = field(default_factory=dict)
    rubrics: dict[str, Rubric] = field(default_factory=dict)
    applications: dict[str, Application] = field(default_factory=dict)
    tokens: dict[str, str] = field(default_factory=dict)  # code -> status link token
    invitations: dict = field(default_factory=dict)
    kits: dict[str, InterviewKit] = field(default_factory=dict)
    slots: dict = field(default_factory=dict)
    bookings: dict = field(default_factory=dict)
    decisions: dict = field(default_factory=dict)
    offers: dict = field(default_factory=dict)
    steps: list = field(default_factory=list)

    def at(self, when: datetime, step: Callable[[], None]) -> None:
        self.steps.append((when, len(self.steps), step))


def person(code: str) -> data.Person:
    return next(p for p in data.PEOPLE if p.code == code)


# ---------- users, jobs, rubrics ----------
def _users(db: Session, world: World) -> None:
    for spec in data.USERS:
        password = auth.generate_password()
        user = User(
            email=spec.email,
            full_name=spec.name,
            role=UserRole(spec.role),
            password_hash=auth.hash_password(password),
            is_active=True,
            must_change_password=False,
        )
        db.add(user)
        db.flush()
        record(db, SEED_ACTOR, "user_created", "user", user.id, {"email": spec.email})
        world.users[spec.key] = user
        world.passwords[spec.key] = password
    db.commit()


def rubric_dimensions(spec: data.DemoJob) -> list[dict]:
    draft = RubricDraft.model_validate(
        {"dimensions": [{k: v for k, v in d.items() if k != "keywords"} for d in spec.rubric]}
    )
    return [d.model_dump() for d in draft.dimensions]


def _job(db: Session, world: World, spec: data.DemoJob) -> None:
    owner, admin = world.users[spec.owner], world.users["admin"]
    description = f"{data.MARKER}. Invented for the demonstration; not a real vacancy.\n\n"
    description += spec.summary
    out = create_job(
        JobCreate(
            title=spec.title,
            description=description,
            department=spec.department,
            location=spec.location,
            employment_type="full_time",
            closes_at=world.clock.day(45),
            shortlist_target=spec.shortlist_target,
        ),
        user=owner,
        db=db,
    )
    job = db.get(Job, out.id)
    draft = apply_lint(RubricDraft.model_validate({"dimensions": rubric_dimensions(spec)}))
    rubric = Rubric(
        job_id=job.id,
        version=1,
        status=RubricStatus.draft,
        source=RubricSource.manual,
        dimensions=[d.model_dump() for d in draft.dimensions],
        notes=["Written for the synthetic demo; anchors describe evidence, not people."],
        warnings=draft.warnings,
    )
    db.add(rubric)
    db.flush()
    record(db, owner, "rubric_edited", "job", job.id, {"rubric_id": rubric.id, "version": 1})
    db.commit()
    world.clock.now += timedelta(minutes=40)
    approve_rubric(rubric.id, RubricApprove(), user=admin, db=db)
    rubric.approved_at = world.clock.now  # the router reads the real clock
    world.clock.now += timedelta(minutes=20)
    publish_job(job.id, user=owner, db=db)
    job.published_at = world.clock.now
    world.clock.now += timedelta(hours=2)
    for key in ("interviewer1", "interviewer2"):
        assign_interviewer(job.id, AssignBody(user_id=world.users[key].id), user=owner, db=db)
    create_stage(
        job.id,
        StageBody(
            name=spec.stage_name,
            duration_minutes=60,
            dimension_keys=list(spec.stage_dimensions),
            interviewer_ids=[world.users["interviewer1"].id, world.users["interviewer2"].id],
        ),
        user=owner,
        db=db,
    )
    db.commit()
    world.jobs[spec.key] = job
    world.rubrics[spec.key] = rubric
    world.stages[spec.key] = db.scalars(
        select(InterviewStage).where(InterviewStage.job_id == job.id)
    ).one()


# ---------- the CV ----------
def cv_text(p: data.Person) -> str:
    lines = [CV_BANNER, "", p.name, f"{p.email} | +92 300 555 {int(p.code[1:]):04d}"]
    if p.github:
        lines.append(f"{data.GITHUB}{p.github}")
    lines += ["", "EDUCATION"]
    for e in p.education:
        lines.append(f"{e['degree']} {e['field']}, {e['institution']} ({e['start']} - {e['end']})")
    lines += ["", "EXPERIENCE"]
    for x in p.experience:
        lines.append(f"{x['title']}, {x['organization']} ({x['start']} - {x['end']})")
        lines.append(x["description"])
    if p.projects:
        lines += ["", "PROJECTS"]
        for pr in p.projects:
            lines += [f"{pr['name']} ({', '.join(pr['technologies'])})", pr["description"]]
            if pr.get("link"):
                lines.append(pr["link"])
    if p.certifications or p.publications:
        lines += ["", "CERTIFICATIONS AND PUBLICATIONS"]
        lines += [f"{c['name']}, {c['issuer']} ({c['date']})" for c in p.certifications]
        lines += [f"{x['title']}, {x['venue']} ({x['year']})" for x in p.publications]
    lines += ["", "SKILLS", ", ".join(p.skills)]
    return "\n".join(lines)


def cv_pdf(text: str) -> bytes:
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    for i, line in enumerate(text.split("\n")):
        bold = i == 0 or line.isupper()
        pdf.set_font("Helvetica", "B" if bold else "", 10 if i else 9)
        if line:
            pdf.multi_cell(0, 5, line, new_x="LMARGIN", new_y="NEXT")
        else:
            pdf.ln(3)
    return bytes(pdf.output())


def profile_of(p: data.Person) -> dict:
    links = [{"url": pr["link"], "kind": "code_repository", "source": "cv"}
             for pr in p.projects if pr.get("link")]  # fmt: skip
    links += [{"url": c["link"], "kind": "certificate", "source": "cv"}
              for c in p.certifications if c.get("link")]  # fmt: skip
    return {
        "name": p.name,
        "email": p.email,
        "phone": f"+92 300 555 {int(p.code[1:]):04d}",
        "summary": "Synthetic demo profile.",
        "education": p.education,
        "experience": p.experience,
        "projects": p.projects,
        "skills": p.skills,
        "certifications": p.certifications,
        "publications": p.publications,
        "links": links,
    }


# ---------- stage 2: application and parsing ----------
def _apply(db: Session, world: World, p: data.Person) -> None:
    job = world.jobs[p.job]
    text = cv_text(p)
    folder = Path(settings.upload_dir) / "synthetic-demo"
    folder.mkdir(parents=True, exist_ok=True)
    cv_path = folder / f"{p.code.lower()}-{p.name.lower().replace(' ', '-')}.pdf"
    cv_path.write_bytes(cv_pdf(text))
    form_links = (
        [{"url": f"{data.GITHUB}{p.github}", "kind": "code_repository", "source": "form"}]
        if p.github
        else []
    )
    candidate = Candidate(name=p.name, email=p.email)
    db.add(candidate)
    db.flush()
    token = secrets.token_urlsafe(24)
    application = Application(
        job_id=job.id,
        candidate_id=candidate.id,
        cv_path=str(cv_path),
        consent_given=True,
        consent_at=world.clock.now,
        consent_version="synthetic",
        phone=f"+92 300 555 {int(p.code[1:]):04d}",
        form_links=form_links,
        status_token_hash=hash_token(token),
    )
    db.add(application)
    db.flush()
    pending = {
        **ProfileSchema().model_dump(),
        "raw_text": text,
        "parse_status": "pending",
        "parse_error": None,
    }
    db.add(Profile(application_id=application.id, data=pending, links=form_links))
    db.add(
        AuditLog(
            actor="candidate",
            action="application_created",
            entity_type="application",
            entity_id=application.id,
            detail={"consent_version": "synthetic"},
        )
    )
    db.flush()
    world.clock.now += timedelta(minutes=3)
    parsed = ProfileSchema.model_validate(profile_of(p))
    finish_parse(db, application.id, parsed, text, "parsed", None)
    world.applications[p.code] = application
    world.tokens[p.code] = token


def _self_id(db: Session, world: World, p: data.Person) -> None:
    if p.self_id is not None:
        self_id.save(db, world.applications[p.code], p.self_id)
        db.commit()


# ---------- stage 3a: verification ----------
class RecordedVerifier:
    """Plays back the recorded results of one online verifier; nothing is fetched."""

    needs_network = True

    def __init__(self, name: str, results: dict[str, VerificationResult]):
        self.name = name
        self.results = results

    def applies_to(self, claim) -> bool:
        return claim.id in self.results

    def verify(self, claim, context) -> VerificationResult:
        return self.results[claim.id]


def _no_network(url, headers=None):
    raise RuntimeError("the demo seed makes no requests")


def recorded_verifiers(p: data.Person) -> list[RecordedVerifier]:
    by_name: dict[str, dict[str, VerificationResult]] = {}
    for r in p.recorded:
        by_name.setdefault(r.verifier, {})[r.claim_id] = VerificationResult(
            r.verdict,
            r.confidence,
            r.reason,
            evidence=[{"url": r.url, "snippet": r.snippet}],
            notes=[RECORDED_NOTE],
            flags=list(r.flags),
        )
    return [RecordedVerifier(name, results) for name, results in by_name.items()]


def _verify(db: Session, world: World, p: data.Person) -> None:
    """The real date checks, plus the recorded online checks, stored the way the verification
    service stores a run."""
    application = world.applications[p.code]
    verification = verification_service.begin_verification(db, application, "system")
    verification.mode = "online"
    verification.started_at = world.clock.now
    profile = application.profile
    claims = extract_claims(profile.data, profile.links)
    known = {c.id for c in claims}
    missing = [r.claim_id for r in p.recorded if r.claim_id not in known]
    if missing:
        raise ValueError(f"{p.code}: recorded results for claims that do not exist: {missing}")
    context = make_context(
        claims, today=world.clock.now.date(), candidate_name=p.name, fetch=_no_network
    )
    verifiers = [DateConsistencyVerifier(), *recorded_verifiers(p)]
    results = run_verifiers(claims, context, "online", verifiers)
    world.clock.now += timedelta(minutes=2)
    for items in results.values():
        for item in items:
            item.checked_at = world.clock.now
    verification.results = {cid: [r.to_dict() for r in items] for cid, items in results.items()}
    verification.counts = count_results(results)
    verification.status = verification_service.VerificationStatus.done
    verification.finished_at = world.clock.now
    record(
        db,
        "system",
        "verification_completed",
        "application",
        application.id,
        {"mode": "online", "requests": 0, "synthetic": True, **verification.counts},
    )
    db.commit()


# ---------- stage 3b: assessment ----------
def _cited(p: data.Person, spec: dict, claims: list) -> list[str]:
    """The claims that mention the dimension, experience and projects first, at most three."""
    order = {"experience": 0, "project": 1, "certification": 2, "publication": 2, "education": 3}
    patterns = [re.compile(rf"(?<![\w]){k}(?![\w])", re.IGNORECASE) for k in spec["keywords"]]
    found = [c for c in claims if c.kind != "link" and any(x.search(c.text) for x in patterns)]
    found.sort(key=lambda c: order.get(c.kind, 4))
    return [c.id for c in found[:3]]


def _sections(p: data.Person, job: data.DemoJob, claims: list) -> list[SectionResult]:
    section_of = {c.id: c.section for c in claims}
    by_section: dict[str, list[DimResult]] = {s: [] for s in SECTIONS}
    for spec in job.rubric:
        level = p.levels[spec["key"]]
        anchor = spec["anchors"][level - 1]["description"] if level else None
        if level is None:
            by_section["experience"].append(
                DimResult(spec["key"], None, [], "Nothing in the CV shows this dimension.")
            )
            continue
        cited = _cited(p, spec, claims)
        if not cited:
            raise ValueError(f"{p.code}: no claim mentions '{spec['key']}' for level {level}")
        rationale = f"Matches level {level}: {anchor}"
        by_section[section_of[cited[0]]].append(DimResult(spec["key"], level, cited, rationale))
    return [SectionResult(s, "llm", results) for s, results in by_section.items() if results]


def _assess(db: Session, world: World, p: data.Person) -> None:
    """Fixed levels, aggregated by the real assessment code over the real claims and verdicts."""
    application = world.applications[p.code]
    job = next(j for j in data.JOBS if j.key == p.job)
    rubric = world.rubrics[p.job]
    assessment_service.begin_assessment(db, application, rubric, "system")
    db.flush()
    assessment = db.scalars(
        select(Assessment).where(Assessment.application_id == application.id)
    ).one()
    assessment.model = DEMO_MODEL
    assessment.mode = "holistic"
    assessment.started_at = world.clock.now
    profile = application.profile
    claims = extract_claims(profile.data, profile.links)
    corroboration = corroborate(claims, world.clock.now.date())
    for claim_id, results in assessment_service.stored_verifications(application).items():
        if claim_id in corroboration:
            corroboration[claim_id] = merge(corroboration[claim_id], results)
    sections = _sections(p, job, claims)
    section_of = {c.id: c.section for c in claims}
    evidence = {
        cid: Evidence(
            c.verdict,
            c.confidence,
            c.externally_supported,
            section=section_of.get(cid),
            flags=sorted({f for v in c.verifications for f in v.get("flags", [])}),
        )
        for cid, c in corroboration.items()
    }
    result = AssessmentResult(
        claims, corroboration, sections, aggregate(rubric.dimensions, sections, evidence)
    )
    world.clock.now += timedelta(minutes=4)
    assessment_service._store(db, application, assessment, result)
    assessment.notes = [SYNTHETIC_NOTE, *assessment.notes]
    assessment.status = AssessmentStatus.done
    assessment.finished_at = world.clock.now
    application.stage = ApplicationStage.screened
    record(
        db,
        "system",
        "assessment_completed",
        "application",
        application.id,
        {
            "rubric_version": rubric.version,
            "overall_fit": assessment.overall_fit,
            "coverage": assessment.coverage,
            "fit_adjusted": assessment.fit_adjusted,
            "mode": assessment.mode,
            "flags": len(assessment.flags),
            "synthetic": True,
        },
    )
    db.commit()


# ---------- stage 4: ranking and shortlisting ----------
SHORTLISTED = ("shortlisted", "invited", "upcoming", "interviewed", "hold", "rejected",
               "offer_pending", "hired")  # fmt: skip


def _rank_and_shortlist(db: Session, world: World, job: data.DemoJob) -> None:
    owner = world.users[job.owner]
    refresh_ranking(db, world.jobs[job.key].id, "applications assessed", owner)
    db.commit()
    for p in (p for p in data.PEOPLE if p.job == job.key):
        if p.story == "screened":
            continue
        world.clock.now += timedelta(minutes=6)
        decision = "shortlist" if p.story in SHORTLISTED else "reject"
        shortlist_service.decide_many(
            db,
            world.jobs[job.key].id,
            [world.applications[p.code].id],
            decision,
            owner,
            p.shortlist_reason,
        )
        db.commit()


# ---------- stages 5 and 6: invitations, kits, slots, bookings, scorecards ----------
def _invite(db: Session, world: World, p: data.Person) -> None:
    job = next(j for j in data.JOBS if j.key == p.job)
    application = world.applications[p.code]
    invitation, kit, _token = interview_service.invite(
        db, application, world.stages[p.job], world.users[job.owner]
    )
    db.flush()
    # The kit, the way the queued job would build it with the model down: template questions.
    stage = world.stages[p.job]
    interview_service.note_sources(db, kit)
    result = fallback_kit(interview_service.build_kit_input(db, application, stage))
    world.clock.now += timedelta(minutes=1)
    interview_service.finish_kit(db, kit, result, 0.4)
    kit.notes = [*kit.notes, "Synthetic demo: built by scripts/seed_demo.py."]
    for queued in db.scalars(
        select(QueueJob).where(
            QueueJob.kind == QueueKind.interview_kit,
            QueueJob.target_id == kit.id,
            QueueJob.status == QueueStatus.queued,
        )
    ):
        queue_service.mark_done(queued, world.clock.now)
    db.commit()
    world.invitations[p.code] = invitation
    world.kits[p.code] = kit


def _slots(db: Session, world: World, job_key: str, starts: list[datetime]) -> list:
    """One-hour slots on the calendar of the job's slot interviewer (times are naive UTC)."""
    job = next(j for j in data.JOBS if j.key == job_key)
    interviewer = world.users[job.slot_interviewer]
    out = []
    for start in starts:
        out += scheduling_service.create_slots(
            db,
            interviewer,
            world.stages[job_key],
            interviewer.id,
            start.replace(tzinfo=UTC),
            (start + timedelta(hours=1)).replace(tzinfo=UTC),
            scheduling_service.DEFAULT_ZONE,
        )
    db.commit()
    return out


def _book(db: Session, world: World, code: str) -> None:
    booking = scheduling_service.book(db, world.invitations[code], world.slots[code].id, CANDIDATE)
    db.commit()
    world.bookings[code] = booking


def _scorecard(db: Session, world: World, code: str, who: str, card: data.Card) -> None:
    booking, kit = world.bookings[code], world.kits[code]
    user = world.users[who]
    ratings = {k: {"level": level, "notes": notes} for k, (level, notes) in card.ratings.items()}
    scorecard_service.save_draft(db, booking, user, ratings, card.recommendation, card.summary)
    world.clock.now += timedelta(minutes=25)
    names = {d["key"]: d["name"] for d in world.rubrics[person(code).job].dimensions}
    result = scorecard_service.submit(db, booking, user, names, False, kit.id, kit.version)
    if not result.submitted:
        raise ValueError(f"{code}: the scorecard text trips the lint: {result.warnings}")
    scheduling_service.sync_stage(db, world.applications[code], user)
    db.commit()


# ---------- stage 7: decisions, offers, feedback, review ----------
def _decide(db: Session, world: World, code: str, outcome: str, who: str) -> None:
    p = person(code)
    world.decisions[code] = decision_service.propose(
        db, world.applications[code], world.users[who], outcome, p.decision_reason, False
    )
    db.commit()


def _approve_and_send(db: Session, world: World, code: str) -> None:
    admin, owner = world.users["admin"], world.users["recruiter1"]
    application = world.applications[code]
    decision_service.approve(
        db, world.decisions[code], admin, "Approved: within budget and the panel agrees."
    )
    db.commit()
    world.clock.now += timedelta(hours=1)
    details = offer_service.clean_details(
        application,
        world.clock.weekday(25),
        None,
        None,
        "PKR 180,000 per month, with annual review. (Synthetic demo offer.)",
        7,
    )
    offer, _token = offer_service.send(db, application, owner, details)
    db.commit()
    world.offers[code] = offer


def _accept(db: Session, world: World, code: str) -> None:
    offer_service.accept(db, world.offers[code])
    db.commit()


def _feedback(db: Session, world: World, code: str, who: str) -> None:
    user = world.users[who]
    row = feedback_service.prepare(db, world.applications[code], user)
    db.commit()
    world.clock.now += timedelta(minutes=20)
    # Like a recruiter would: rewrite the generated sentences, then approve.
    written = data.FEEDBACK[code]

    def texts(items):
        return [written.get(item.get("dimension_key"), item["text"]) for item in items]

    feedback_service.edit(db, row, user, texts(row.strengths), texts(row.development))
    db.commit()
    world.clock.now += timedelta(minutes=10)
    feedback_service.approve(db, row, user)
    db.commit()


def _review_request(db: Session, world: World, code: str, message: str) -> None:
    review_service.request_review(db, world.applications[code], message)
    db.commit()


def _note(db: Session, world: World, code: str, author: str, body: str) -> None:
    db.add(
        Note(
            application_id=world.applications[code].id,
            author_id=world.users[author].id,
            body=body,
            visibility=NoteVisibility.team,
        )
    )
    db.commit()


# ---------- the timeline ----------
# Past interviews: code -> (weekdays before today, local time).
PAST_INTERVIEWS = {
    "B1": (-9, "10:00"),
    "B3": (-8, "11:00"),
    "D1": (-8, "15:00"),
    "B2": (-7, "10:00"),
    "F1": (-7, "14:00"),
    "B4": (-6, "11:00"),
    "D4": (-5, "15:00"),
}
# Interviews booked in the coming week: code -> (weekdays from today, local time).
UPCOMING = {"B5": (1, "11:00"), "D2": (2, "15:00"), "D3": (3, "10:00"), "F2": (4, "14:00")}
# Open slots for the candidates who are invited but have not booked yet.
OPEN_SLOTS = {"B6": [(2, "10:00"), (2, "11:30"), (5, "10:00")], "F3": [(3, "14:00"), (5, "15:00")]}


def plan(db: Session, world: World) -> None:
    c = world.clock

    def step(when: datetime, fn: Callable, *args) -> None:
        world.at(when, lambda: fn(db, world, *args))

    # applications over a week, the three jobs interleaved
    order = sorted(data.PEOPLE, key=lambda p: (int(p.code[1:]), p.job))
    for i, p in enumerate(order):
        applied = c.at(-26 + (i * 8) // len(order), f"{9 + (i * 5) % 13:02d}:{(i * 17) % 60:02d}")
        step(applied, _apply, p)
        step(applied + timedelta(minutes=45), _self_id, p)
        step(applied + timedelta(minutes=10), _verify, p)
        step(applied + timedelta(minutes=20), _assess, p)

    for n, job in enumerate(data.JOBS):
        step(c.at(-17, f"{10 + n}:00"), _rank_and_shortlist, job)

    # past interviews: invited 15 days ago, slots published, booked by the candidate
    for n, (code, (offset, at)) in enumerate(PAST_INTERVIEWS.items()):
        p = person(code)
        start = c.utc(c.weekday(offset), at)
        step(c.at(-15, f"10:{n * 5:02d}"), _invite, p)

        def publish(db, world, code=code, start=start, job=p.job):
            world.slots[code] = _slots(db, world, job, [start])[0]

        world.at(c.at(-15, f"12:{n * 5:02d}"), lambda f=publish: f(db, world))
        step(c.at(-15, f"18:{n * 5:02d}"), _book, code)
        for k, who in enumerate(("interviewer1", "interviewer2")):
            step(start + timedelta(hours=2 + k), _scorecard, code, who, p.cards[k])

    # decisions after the interviews
    step(c.at(-9, "16:00"), _decide, "B1", "offer", "recruiter1")
    step(c.at(-8, "10:00"), _approve_and_send, "B1")
    step(c.at(-6, "19:30"), _accept, "B1")
    step(c.at(-4, "09:30"), _note, "B4", *data.NOTES["B4"])
    step(c.at(-8, "12:00"), _decide, "B3", "reject", "recruiter1")
    step(c.at(-7, "10:00"), _feedback, "B3", "recruiter1")
    step(c.at(-8, "16:00"), _decide, "D1", "reject", "recruiter2")
    step(c.at(-7, "11:00"), _feedback, "D1", "recruiter2")
    step(c.at(-7, "15:00"), _decide, "F1", "reject", "recruiter1")
    step(c.at(-6, "10:00"), _feedback, "F1", "recruiter1")
    step(c.at(-3, "12:00"), _decide, "D4", "hold", "recruiter2")
    step(c.at(-2, "21:00"), _review_request, *data.REVIEW_REQUEST)
    step(c.at(-1, "15:00"), _decide, "B2", "offer", "recruiter2")

    # the coming week: invited three days ago, slots published, most booked
    for n, (code, (ahead, at)) in enumerate(UPCOMING.items()):
        p = person(code)
        start = c.utc(c.weekday(ahead), at)
        step(c.at(-3, f"10:{n * 5:02d}"), _invite, p)

        def publish_upcoming(db, world, code=code, start=start, job=p.job):
            world.slots[code] = _slots(db, world, job, [start])[0]

        world.at(c.at(-3, f"12:{n * 5:02d}"), lambda f=publish_upcoming: f(db, world))
        step(c.at(-2, f"20:{n * 5:02d}"), _book, code)
    for n, (code, times) in enumerate(OPEN_SLOTS.items()):
        p = person(code)
        starts = [c.utc(c.weekday(d), at) for d, at in times]
        step(c.at(-2, f"10:{n * 5:02d}"), _invite, p)
        world.at(
            c.at(-2, f"12:{n * 5:02d}"),
            lambda job=p.job, starts=starts: _slots(db, world, job, starts),
        )


def seed(db: Session, now: datetime | None = None) -> dict:
    """Write the demo. Returns what was written, with the logins and status links. The caller
    writes the credentials file."""
    existing = already_seeded(db)
    if existing:
        return {"created": False, "job_ids": [j.id for j in existing]}
    real_now = (now or auth.now()).replace(minute=0, second=0, microsecond=0)
    clock = Clock(real_now)
    world = World(clock)
    with clock_set_back(db, clock):
        clock.now = clock.at(-31, "09:00")
        _users(db, world)
        for n, job in enumerate(data.JOBS):
            clock.now = clock.at(-30, f"{10 + n * 2}:00")
            _job(db, world, job)
        plan(db, world)
        for when, _, step in sorted(world.steps, key=lambda s: (s[0], s[1])):
            clock.now = max(clock.now, when)
            step()
    queued = db.scalars(select(QueueJob).where(QueueJob.status == QueueStatus.queued)).all()
    if queued:
        raise RuntimeError(f"The seed left queued jobs behind: {[(j.kind, j.id) for j in queued]}")
    return summary(db, world)


def summary(db: Session, world: World) -> dict:
    by_job = {}
    for key, job in world.jobs.items():
        stages: dict[str, int] = {}
        for p in data.PEOPLE:
            if p.job == key:
                stage = db.get(Application, world.applications[p.code].id).stage.value
                stages[stage] = stages.get(stage, 0) + 1
        by_job[key] = {"job_id": job.id, "title": job.title, "stages": stages}
    return {
        "created": True,
        "job_ids": [j.id for j in world.jobs.values()],
        "jobs": by_job,
        "users": [
            {
                "key": u.key,
                "name": u.name,
                "email": u.email,
                "role": u.role,
                "does": u.does,
                "password": world.passwords[u.key],
            }
            for u in data.USERS
        ],
        "candidates": [
            {
                "code": p.code,
                "name": p.name,
                "job": world.jobs[p.job].title,
                "application_id": world.applications[p.code].id,
                "reference": reference(world.applications[p.code].id),
                "stage": db.get(Application, world.applications[p.code].id).stage.value,
                "status_link": f"{settings.public_base_url.rstrip('/')}/status/"
                f"{world.tokens[p.code]}",
            }
            for p in data.PEOPLE
        ],
    }


def credentials_text(result: dict, where: str) -> str:
    lines = [
        "CVere G2 demo: logins and candidate status links. SYNTHETIC DEMO DATA.",
        f"Database: {where}",
        f"Written: {datetime.now(UTC):%Y-%m-%d %H:%M} UTC. Keep this file private; it is "
        "gitignored (data/).",
        "",
        "Staff logins (log in at /login)",
    ]
    for u in result["users"]:
        lines.append(
            f"  {u['role']:<12} {u['email']:<40} {u['password']}   {u['name']}: {u['does']}"
        )
    lines += [
        "",
        "Candidates: demo code (docs/demo-guide.md), the blinded reference staff see, the stage,",
        "and the status link (what the candidate sees; no login)",
    ]
    for c in result["candidates"]:
        lines.append(
            f"  {c['code']:<4} {c['reference']}  {c['name']:<16} {c['job']:<24} "
            f"{c['stage']:<20} {c['status_link']}"
        )
    return "\n".join(lines) + "\n"


# ---------- running it ----------
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build the synthetic G2 demo data (see the module doc and docs/demo-guide.md)."
    )
    parser.add_argument("--yes", action="store_true", help="really write to the database")
    parser.add_argument(
        "--database-url",
        help="the database to seed (default: DATABASE_URL from the environment or .env)",
    )
    parser.add_argument(
        "--force", action="store_true", help="seed even if the database has non-demo jobs"
    )
    parser.add_argument(
        "--credentials",
        default=str(CREDENTIALS),
        help=f"where to write the logins and status links (default: {CREDENTIALS})",
    )
    args = parser.parse_args(argv)

    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from backend.app.migrate import check_schema_current

    url = args.database_url or settings.database_url
    engine = create_engine(url)
    where = engine.url.render_as_string(hide_password=True)
    if not args.yes:
        print(f"This writes synthetic demo data to {where}. Run again with --yes to do it.")
        return 2
    try:
        check_schema_current(engine)
        with sessionmaker(bind=engine, autoflush=False)() as db:
            refusal = guard(db, args.force)
            if refusal:
                print(refusal)
                return 1
            result = seed(db)
            db.commit()
    finally:
        engine.dispose()
    if not result["created"]:
        print(
            f"The demo is already in {where} (jobs {result['job_ids']}); nothing was written. "
            "To start again, see 'Resetting the demo' in docs/demo-guide.md."
        )
        return 0
    path = Path(args.credentials)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(credentials_text(result, where), encoding="utf-8")
    print(f"Seeded the synthetic demo in {where}:")
    for job in result["jobs"].values():
        stages = ", ".join(f"{k} {v}" for k, v in sorted(job["stages"].items()))
        print(f"  {job['title']} (job {job['job_id']}): {stages}")
    print(f"Logins and candidate status links: {path} (keep it private).")
    print("Walkthrough: docs/demo-guide.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
