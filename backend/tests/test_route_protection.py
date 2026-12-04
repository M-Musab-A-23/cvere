"""Every route is either public on purpose or protected by require_role, and each role gets
exactly the access the matrix below says.

The first test walks the real route table of the app, so a route added without protection fails
it. The matrix is the one place that says who may do what; the second test checks that the
protection each route declares is the matrix entry, and the third that the server behaves that
way for a visitor and for each role.
"""

import re

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.tests.helpers import login_as

# (method, path template). Everything else under /api needs a login.
PUBLIC = {
    ("GET", "/api/health"),
    ("POST", "/api/auth/login"),
    ("POST", "/api/jobs/{job_id}/applications"),  # a candidate applies
    # the candidate books, moves or cancels an interview through their status link
    ("POST", "/api/public/applications/status/{token}/bookings"),
    ("POST", "/api/public/applications/status/{token}/bookings/{booking_id}/reschedule"),
    ("POST", "/api/public/applications/status/{token}/bookings/{booking_id}/cancel"),
    # the candidate answers an offer through their status link
    ("POST", "/api/public/applications/status/{token}/offer/accept"),
    ("POST", "/api/public/applications/status/{token}/offer/decline"),
    # the candidate asks for a human review of a decision
    ("POST", "/api/public/applications/status/{token}/review"),
    # the candidate's voluntary self-identification: given, changed and removed by the candidate
    ("POST", "/api/public/applications/status/{token}/demographics"),
    ("DELETE", "/api/public/applications/status/{token}/demographics"),
    # the candidate's data rights: a copy of their data, and deleting their application
    ("POST", "/api/public/applications/status/{token}/export"),
    ("POST", "/api/public/applications/status/{token}/delete"),
}
PUBLIC_PREFIXES = ("/api/public/",)  # GET only
# FastAPI's own documentation pages.
FRAMEWORK = {"/openapi.json", "/docs", "/docs/oauth2-redirect", "/redoc"}

ADMIN = {"admin"}
STAFF = {"admin", "recruiter"}
ALL = {"admin", "recruiter", "interviewer"}

# method, path -> roles that may call it
MATRIX = {
    ("POST", "/api/auth/logout"): ALL,
    ("GET", "/api/auth/me"): ALL,
    ("POST", "/api/auth/change-password"): ALL,
    ("GET", "/api/users"): ADMIN,
    ("POST", "/api/users"): ADMIN,
    ("POST", "/api/users/{user_id}/reset-password"): ADMIN,
    ("POST", "/api/users/{user_id}/deactivate"): ADMIN,
    ("POST", "/api/users/{user_id}/reactivate"): ADMIN,
    ("PUT", "/api/users/{user_id}/role"): ADMIN,
    ("GET", "/api/applications/{application_id}/notes"): ALL,
    ("POST", "/api/applications/{application_id}/notes"): ALL,
    ("PATCH", "/api/applications/{application_id}/notes/{note_id}"): ALL,
    ("DELETE", "/api/applications/{application_id}/notes/{note_id}"): ALL,
    ("GET", "/api/applications/{application_id}/cv"): STAFF,
    ("GET", "/api/applications/{application_id}/cv/passages"): STAFF,
    ("GET", "/api/applications/{application_id}/timeline"): STAFF,
    ("GET", "/api/activity"): STAFF,
    ("GET", "/api/activity/filters"): STAFF,
    ("GET", "/api/activity/export.csv"): STAFF,
    ("GET", "/api/dashboard"): STAFF,
    ("GET", "/api/fairness/summary"): ADMIN,
    ("GET", "/api/fairness/jobs/{job_id}"): ADMIN,
    ("GET", "/api/retention"): ADMIN,
    ("GET", "/api/retention/preview"): ADMIN,
    ("POST", "/api/retention/run"): ADMIN,
    ("POST", "/api/retention/applications/{application_id}/archive"): ADMIN,
    ("GET", "/api/jobs/{job_id}/board"): STAFF,
    ("GET", "/api/jobs/{job_id}/interviewers"): STAFF,
    ("POST", "/api/jobs/{job_id}/interviewers"): STAFF,
    ("DELETE", "/api/jobs/{job_id}/interviewers/{user_id}"): STAFF,
    ("GET", "/api/jobs/{job_id}/interview-stages"): ALL,
    ("POST", "/api/jobs/{job_id}/interview-stages"): STAFF,
    ("PUT", "/api/interview-stages/{stage_id}"): STAFF,
    ("DELETE", "/api/interview-stages/{stage_id}"): STAFF,
    ("POST", "/api/applications/{application_id}/interview-invitations"): STAFF,
    ("POST", "/api/interview-invitations/{invitation_id}/message"): STAFF,
    ("GET", "/api/applications/{application_id}/interviews"): ALL,
    ("GET", "/api/interview-kits/{kit_id}"): ALL,
    ("PUT", "/api/interview-kits/{kit_id}"): ALL,
    ("POST", "/api/applications/{application_id}/interview-kits/{stage_id}/regenerate"): STAFF,
    ("POST", "/api/interview-slots"): ALL,
    ("GET", "/api/interview-slots"): ALL,
    ("DELETE", "/api/interview-slots/{slot_id}"): ALL,
    ("POST", "/api/interview-bookings/{booking_id}/cancel"): STAFF,
    ("POST", "/api/interview-bookings/{booking_id}/reschedule"): STAFF,
    ("GET", "/api/interview-bookings/{booking_id}/ics"): ALL,
    ("GET", "/api/interview-bookings/{booking_id}"): ALL,
    ("PUT", "/api/interview-bookings/{booking_id}/scorecard"): ALL,
    ("POST", "/api/interview-bookings/{booking_id}/scorecard/submit"): ALL,
    ("GET", "/api/interview-bookings/{booking_id}/scorecards"): ALL,
    ("POST", "/api/scorecards/{scorecard_id}/unlock"): ADMIN,
    ("GET", "/api/applications/{application_id}/interview-results"): STAFF,
    ("GET", "/api/my-interviews"): ALL,
    ("POST", "/api/jobs/queue/{job_id}/retry"): ADMIN,
    ("GET", "/api/jobs"): ALL,
    ("POST", "/api/jobs"): STAFF,
    ("GET", "/api/jobs/queue"): ALL,
    ("GET", "/api/jobs/{job_id}"): ALL,
    ("PUT", "/api/jobs/{job_id}"): STAFF,
    ("POST", "/api/jobs/{job_id}/publish"): STAFF,
    ("POST", "/api/jobs/{job_id}/close"): STAFF,
    ("GET", "/api/jobs/{job_id}/applications"): ALL,
    ("GET", "/api/jobs/{job_id}/ranking"): STAFF,
    ("POST", "/api/jobs/{job_id}/ranking/refresh"): STAFF,
    ("POST", "/api/jobs/{job_id}/shortlist/bulk"): STAFF,
    ("GET", "/api/jobs/{job_id}/compare"): STAFF,
    ("POST", "/api/jobs/{job_id}/rubric/generate"): STAFF,
    ("GET", "/api/jobs/{job_id}/rubric"): STAFF,
    ("GET", "/api/jobs/{job_id}/rubrics"): STAFF,
    ("PUT", "/api/rubrics/{rubric_id}"): STAFF,
    ("POST", "/api/rubrics/{rubric_id}/approve"): STAFF,
    ("POST", "/api/rubrics/{rubric_id}/revise"): STAFF,
    ("GET", "/api/applications/{application_id}"): ALL,
    ("POST", "/api/applications/{application_id}/reparse"): STAFF,
    ("POST", "/api/applications/{application_id}/assess"): STAFF,
    ("GET", "/api/applications/{application_id}/assessment"): ALL,
    ("POST", "/api/applications/{application_id}/identity"): STAFF,
    ("POST", "/api/applications/{application_id}/verify"): STAFF,
    ("GET", "/api/applications/{application_id}/verification"): ALL,
    ("POST", "/api/applications/{application_id}/shortlist"): STAFF,
    ("POST", "/api/applications/{application_id}/reject"): STAFF,
    ("POST", "/api/applications/{application_id}/undo"): STAFF,
    ("POST", "/api/applications/{application_id}/undo-reject"): STAFF,
    ("GET", "/api/applications/{application_id}/decision-packet"): STAFF,
    ("POST", "/api/applications/{application_id}/decisions"): STAFF,
    ("POST", "/api/applications/{application_id}/release-hold"): STAFF,
    ("GET", "/api/decisions/pending"): ADMIN,
    ("POST", "/api/decisions/{decision_id}/approve"): ADMIN,
    ("POST", "/api/decisions/{decision_id}/return"): ADMIN,
    ("GET", "/api/applications/{application_id}/offer"): STAFF,
    ("POST", "/api/applications/{application_id}/offer/preview"): STAFF,
    ("POST", "/api/applications/{application_id}/offer"): STAFF,
    ("POST", "/api/offers/{offer_id}/message"): STAFF,
    ("GET", "/api/offers/{offer_id}/letter"): STAFF,
    ("POST", "/api/offers/{offer_id}/withdraw"): STAFF,
    ("GET", "/api/applications/{application_id}/feedback"): STAFF,
    ("POST", "/api/applications/{application_id}/feedback"): STAFF,
    ("PUT", "/api/applications/{application_id}/feedback"): STAFF,
    ("POST", "/api/applications/{application_id}/feedback/approve"): STAFF,
    ("GET", "/api/review-requests"): STAFF,
    ("POST", "/api/review-requests/{review_id}/resolve"): STAFF,
}


def is_public(method: str, path: str) -> bool:
    if path in FRAMEWORK:
        return True
    if (method, path) in PUBLIC:
        return True
    return method == "GET" and path.startswith(PUBLIC_PREFIXES)


def declared_roles(route) -> set[str] | None:
    """The roles of the require_role dependency this route has (the narrowest if several), or
    None if it has none."""
    found: list[frozenset] = []
    if getattr(route, "dependant", None) is None:
        return None

    def walk(dependant):
        roles = getattr(dependant.call, "cvere_roles", None)
        if roles is not None:
            found.append(roles)
        for sub in dependant.dependencies:
            walk(sub)

    walk(route.dependant)
    if not found:
        return None
    return set.intersection(*(set(r) for r in found))


def flat_routes():
    """Every route with its path, methods and dependencies. Newer FastAPI keeps an included
    router as one entry; its routes come from `effective_route_contexts`."""
    for entry in app.routes:
        if hasattr(entry, "effective_route_contexts"):
            yield from entry.effective_route_contexts()
        else:
            yield entry


def routes():
    seen = 0
    for route in flat_routes():
        for method in sorted(getattr(route, "methods", None) or ()):
            if method in ("HEAD", "OPTIONS"):
                continue
            seen += 1
            yield route, method, route.path
    assert seen > 30, "the route walk found almost no routes; has FastAPI changed its route table?"


def test_every_route_is_public_on_purpose_or_protected():
    unprotected = []
    for route, method, path in routes():
        if is_public(method, path):
            continue
        if declared_roles(route) is None:
            unprotected.append(f"{method} {path}")
    assert not unprotected, (
        "These routes have no require_role dependency and are not in the public allowlist: "
        + ", ".join(unprotected)
    )


def test_the_public_allowlist_has_no_stale_entries():
    present = {(m, p) for _, m, p in routes()}
    assert PUBLIC <= present


def test_each_routes_declared_roles_are_the_matrix_entry():
    declared = {
        (method, path): declared_roles(route)
        for route, method, path in routes()
        if not is_public(method, path)
    }
    assert declared == MATRIX


def fill(path: str) -> str:
    return re.sub(r"\{[a-z_]+\}", "999999", path)


def send(client, method, path):
    body = {"json": {}} if method in ("POST", "PUT", "PATCH") else {}
    return client.request(method, fill(path), **body)


@pytest.mark.parametrize("method,path", sorted(MATRIX))
def test_a_visitor_without_a_session_gets_401_everywhere(anonymous, method, path):
    with TestClient(app) as client:
        assert send(client, method, path).status_code == 401


@pytest.mark.parametrize("method,path", sorted(MATRIX))
def test_the_server_gives_each_role_the_access_the_matrix_says(method, path):
    allowed = MATRIX[(method, path)]
    for role in ("admin", "recruiter", "interviewer"):
        with TestClient(app) as client:
            login_as(client, role=role)
            status = send(client, method, path).status_code
            if role in allowed:
                assert status not in (401, 403), (role, method, path, status)
            else:
                assert status == 403, (role, method, path, status)
