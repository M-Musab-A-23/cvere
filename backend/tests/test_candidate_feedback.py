"""Feedback for rejected candidates: generated from the packet, free of scores and protected terms,
edited and approved by a recruiter, and shown on the status page only once approved."""

import json
import re
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm.attributes import flag_modified

from agents.decision.feedback import generate, lint_feedback
from backend.app.db import SessionLocal
from backend.app.main import app
from backend.app.models import Application, Rubric
from backend.app.routers.public import hash_token
from backend.tests.helpers import audit_actions, login_as, seed_interviewed

NAMES = ("Ira Panel", "Omar Panel")


def anchors(*texts):
    return [{"level": i, "description": t} for i, t in enumerate(texts, start=1)]


DIMS = [
    {
        "key": "docker",
        "name": "Containers",
        "anchors": anchors(
            "No container use is mentioned.",
            "Ran a container from a tutorial.",
            "Wrote Dockerfiles for a course project.",
            "Built and deployed containerised services.",
            "Operated containerised services in production with monitoring.",
        ),
    },
    {
        "key": "python",
        "name": "Python",
        "anchors": anchors(
            "No Python work.",
            "Lists Python as a skill.",
            "A course project in Python.",
            "A deployed Python service with tests.",
            "Several maintained Python services.",
        ),
    },
    {"key": "sql", "name": "SQL", "anchors": anchors("a", "b", "c", "d", "e")},
    {"key": "talk", "name": "Communication", "anchors": anchors("p", "q", "r", "s", "t")},
]


def packet(levels: dict):
    return {
        "dimensions": [
            {
                "key": d["key"],
                "name": d["name"],
                "weight": 0.25,
                "combined_level": levels.get(d["key"]),
                "interview": [{"interviewer": "Ira Panel", "level": 4}],
                "not_assessed": [],
            }
            for d in DIMS
        ]
    }


# ---------- generation ----------
def test_two_strengths_and_two_development_areas_phrased_from_the_anchors():
    result = generate(packet({"docker": 2.1, "python": 4.4, "sql": 3.8, "talk": 1.9}), DIMS, NAMES)
    assert [s["dimension_key"] for s in result["strengths"]] == ["python", "sql"]
    assert [d["dimension_key"] for d in result["development"]] == ["talk", "docker"]
    python = result["strengths"][0]["text"]
    assert python == (
        "Python: your application and interviews showed evidence of "
        "a deployed Python service with tests."
    )
    docker = result["development"][1]["text"]
    # one level above the level reached (2): the anchor of level 3
    assert docker == (
        "Containers: we would have liked to see more evidence of "
        "writing Dockerfiles for a course project."
    )


def test_the_development_area_is_the_next_anchor_and_level_five_stays_at_five():
    levels = {"docker": 3.0, "python": 5.0, "sql": 5.0, "talk": 5.0}
    result = generate(packet(levels), DIMS, NAMES)
    docker = result["development"][0]["text"]
    assert docker.endswith("more evidence of building and deploying containerised services.")
    top = generate(packet({"docker": 4.6, "python": 5.0, "sql": 5.0, "talk": 5.0}), DIMS, NAMES)
    assert top["development"][0]["text"].endswith(
        "more evidence of operating containerised services in production with monitoring."
    )


def phrased(anchor: str, name: str = "Python") -> tuple[str, str]:
    """The strength and the development sentence built from one anchor."""
    from agents.decision.feedback import _development, _strength

    return _strength(name, anchor), _development(name, anchor)


@pytest.mark.parametrize(
    "anchor,phrase",
    [
        # sentence-style anchors become gerund phrases
        (
            "Built and deployed containerised services.",
            "building and deploying containerised services",
        ),
        ("Wrote Dockerfiles for a course project.", "writing Dockerfiles for a course project"),
        (
            "Has used Python to build software for 6 or more months in a job, or built at least "
            "one substantial project with it (with tests, deployed, or in real use).",
            "using Python to build software for 6 or more months in a job, or building at least "
            "one substantial project with it (with tests, deployed, or in real use)",
        ),
        (
            "Worked in a professional team for 36 or more months and mentored or led others.",
            "working in a professional team for 36 or more months and mentoring or leading others",
        ),
        (
            "For 18 or more months, regularly wrote design documents or runbooks and presented "
            "technical work to stakeholders.",
            "regularly writing design documents or runbooks and presenting technical work to "
            "stakeholders for 18 or more months",
        ),
        (
            "Works daily with designers and product owners and improves designs from what "
            "users do.",
            "working daily with designers and product owners and improving designs from what "
            "users do",
        ),
        (
            "Received finished designs and built them alone.",
            "receiving finished designs and building them alone",
        ),
        # noun-phrase anchors are left as they are
        ("A deployed Python service with tests.", "a deployed Python service with tests"),
        ("Experience with containers in production", "experience with containers in production"),
        ("Several maintained Python services.", "several maintained Python services"),
        ("Advanced Python skills", "advanced Python skills"),
        ("Python services with tests", "Python services with tests"),  # the skill's own name
        # nouns after "and" keep their form
        ("Wrote tests and documents for the API.", "writing tests and documents for the API"),
    ],
)
def test_sentence_and_noun_phrase_anchors_both_read_as_grammatical_feedback(anchor, phrase):
    strength, development = phrased(anchor)
    assert strength == f"Python: your application and interviews showed evidence of {phrase}."
    assert development == f"Python: we would have liked to see more evidence of {phrase}."


@pytest.mark.parametrize(
    "anchor",
    [
        "Python to build software appears only in a skills list; no work or project using it is "
        "described.",
        "No collaboration with design or product described.",
        "Teamwork is only claimed in a skills list or summary.",
    ],
)
def test_an_anchor_that_cannot_become_a_phrase_is_quoted_not_spliced(anchor):
    strength, development = phrased(anchor)
    quoted = anchor.rstrip(".")
    assert strength.endswith(f'matched this description: "{quoted}".')
    assert development.endswith(f'evidence matching this description: "{quoted}".')
    assert "evidence of" not in strength


def test_no_anchor_of_the_rubrics_in_the_repository_gives_a_spliced_sentence():
    """Run every anchor of the evaluation rubric and the demo rubrics through the template: none
    may put a finite verb form straight after "evidence of"."""
    import sys
    from pathlib import Path

    from evaluation.m4.make_labelled_set import RUBRIC

    sys.path.insert(0, str(Path(__file__).parents[2]))
    from scripts import demo_data

    rubrics = [json.loads(RUBRIC.read_text(encoding="utf-8"))["dimensions"]]
    rubrics += [
        [d for d in value if isinstance(d, dict) and "anchors" in d]
        for value in vars(demo_data).values()
        if isinstance(value, list) and value and isinstance(value[0], dict)
    ]
    checked = 0
    for dims in rubrics:
        for dim in dims:
            for entry in dim["anchors"]:
                for text in phrased(entry["description"], dim["name"]):
                    checked += 1
                    assert not re.search(
                        r"evidence of (?:has|have|had|wrote|built|worked|used|received|works|"
                        r"designs|shapes|owns|led|ran|no)",
                        text,
                    ), text
    assert checked >= 80


def test_no_scores_ranks_levels_or_names_appear():
    result = generate(packet({"docker": 2.1, "python": 4.4, "sql": 3.8, "talk": 1.9}), DIMS, NAMES)
    text = json.dumps(result)
    for banned in ("level", "score", "rank", "4.4", "2.1", "Ira", "Omar", "Panel"):
        assert banned.lower() not in text.lower(), banned
    for item in result["strengths"] + result["development"]:
        assert lint_feedback(item["text"], NAMES) == []


def test_an_anchor_that_fails_the_lint_gives_a_plain_sentence():
    dims = [
        {
            "key": "python",
            "name": "Python",
            "anchors": anchors(
                "x",
                "x",
                "Reached level 3 in the school ranking.",
                "A young team's lead developer.",
                "Ira Panel praised the code.",
            ),
        }
    ]
    data = {
        "dimensions": [
            {
                "key": "python",
                "name": "Python",
                "weight": 1,
                "combined_level": 3.0,
                "interview": [],
                "not_assessed": [],
            }
        ]
    }
    strength = generate(data, dims, NAMES)["strengths"][0]["text"]
    assert strength == "Python: your application and interviews showed relevant evidence."
    data["dimensions"][0]["combined_level"] = 4.0  # the strength anchor is level 4: protected term
    assert generate(data, dims, NAMES)["strengths"][0]["text"].endswith("relevant evidence.")
    data["dimensions"][0]["combined_level"] = 2.0  # development anchor is level 3: the lint
    development = generate(data, dims, NAMES)["development"]
    assert development == [] or "more evidence in this area" in development[0]["text"]


def test_dimensions_without_a_level_are_left_out_and_few_dimensions_give_few_points():
    result = generate(packet({"python": 4.0, "sql": 2.0}), DIMS, NAMES)
    assert [s["dimension_key"] for s in result["strengths"]] == ["python", "sql"]
    assert result["development"] == []
    assert generate(packet({}), DIMS, NAMES) == {"strengths": [], "development": []}


def test_lint_feedback_catches_protected_terms_scores_and_names():
    assert lint_feedback("You are too young for this.")
    assert lint_feedback("You scored 3 out of 5.")
    assert lint_feedback("Your rank was low.")
    assert lint_feedback("Omar thought you were weak.", NAMES)
    assert lint_feedback("We would have liked to see more evidence of testing.", NAMES) == []


# ---------- through the API ----------
@pytest.fixture
def client():
    with TestClient(app) as client:
        yield client


NO_CARDS = [
    {"python": (2, "Thin."), "sql": (2, ""), "recommendation": "no"},
    {"python": (2, "Weak."), "sql": (3, ""), "recommendation": "strong_no"},
]


@pytest.fixture
def rejected(client):
    case = seed_interviewed(client, name="Kim Candidate", cv=[2, 2, 4, 4], cards=NO_CARDS)
    token = f"tok-{uuid.uuid4().hex}"
    with SessionLocal() as db:
        db.get(Application, case["application"]).status_token_hash = hash_token(token)
        rubric = db.query(Rubric).filter_by(job_id=case["job"]).one()
        rubric.dimensions = [
            {
                **d,
                "anchors": [
                    {"level": i, "description": f"Evidence {d['key']} step {i}."}
                    for i in range(1, 6)
                ],
            }
            for d in rubric.dimensions
        ]
        flag_modified(rubric, "dimensions")
        db.commit()
    login_as(client, role="recruiter")
    done = client.post(
        f"/api/applications/{case['application']}/decisions",
        json={"outcome": "reject", "reason": "Not enough depth in the core skills."},
    )
    assert done.status_code == 201, done.text
    return {**case, "token": token}


def feedback_url(case, suffix=""):
    return f"/api/applications/{case['application']}/feedback{suffix}"


def status(case):
    with TestClient(app) as visitor:
        visitor.cookies.clear()
        return visitor.get(f"/api/public/applications/status/{case['token']}").json()


def test_feedback_is_prepared_as_a_draft_and_nothing_is_shown_to_the_candidate(client, rejected):
    assert client.get(feedback_url(rejected)).json() == {"feedback": None, "can_prepare": True}
    made = client.post(feedback_url(rejected))
    assert made.status_code == 201, made.text
    body = made.json()
    assert (
        body["status"] == "draft" and len(body["strengths"]) == 2 and len(body["development"]) == 2
    )
    assert [s["dimension_key"] for s in body["strengths"]] == ["git", "talk"]
    assert [d["dimension_key"] for d in body["development"]] == ["python", "sql"]
    assert "Evidence git step 4" in body["strengths"][0]["text"].replace("evidence", "Evidence")
    assert (
        status(rejected)["feedback"] is None and status(rejected)["stage_label"] == "Decision made"
    )
    assert "feedback_prepared" in audit_actions(rejected["application"])


def test_the_recruiter_edits_and_approves_and_only_then_the_candidate_sees_it(client, rejected):
    made = client.post(feedback_url(rejected)).json()
    strengths = [s["text"] for s in made["strengths"]]
    development = [d["text"] for d in made["development"]]
    development[0] = "SQL: we would have liked to see more evidence of designing schemas."
    edited = client.put(
        feedback_url(rejected), json={"strengths": strengths, "development": development}
    )
    assert edited.status_code == 200 and edited.json()["edited"] is True
    assert status(rejected)["feedback"] is None  # an edit is not an approval
    approved = client.post(feedback_url(rejected, "/approve"))
    assert approved.status_code == 200 and approved.json()["status"] == "approved"
    shown = status(rejected)["feedback"]
    assert shown["development"][0] == development[0]
    assert len(shown["strengths"]) == 2 and all(isinstance(t, str) for t in shown["strengths"])
    # nothing else about the case reaches the page
    page = json.dumps(status(rejected))
    for leaked in ("combined", "Ira", "Omar", "recommendation", "fit", "Kim Candidate"):
        assert leaked.lower() not in page.lower(), leaked
    assert client.post(feedback_url(rejected, "/approve")).status_code == 409
    # editing an approved feedback hides it until it is approved again
    again = client.put(
        feedback_url(rejected), json={"strengths": strengths, "development": development}
    )
    assert again.json()["status"] == "draft" and status(rejected)["feedback"] is None
    client.post(feedback_url(rejected, "/approve"))
    assert status(rejected)["feedback"] is not None
    actions = audit_actions(rejected["application"])
    assert actions.count("feedback_approved") == 2 and "feedback_edited" in actions


def test_an_edit_that_breaks_the_rules_is_refused(client, rejected):
    made = client.post(feedback_url(rejected)).json()
    strengths = [s["text"] for s in made["strengths"]]
    development = [d["text"] for d in made["development"]]
    for bad, why in [
        ("You scored 3 out of 5 on this.", "score"),
        ("You were too young for the team.", "young"),
        ("Ira Panel thought you were weak.", "interviewer"),
        ("   ", "empty"),
        ("x" * 600, "500"),
    ]:
        response = client.put(
            feedback_url(rejected),
            json={"strengths": [bad, strengths[1]], "development": development},
        )
        assert response.status_code == 422, why
    short = client.put(
        feedback_url(rejected), json={"strengths": strengths[:1], "development": development}
    )
    assert short.status_code == 422
    assert client.get(feedback_url(rejected)).json()["feedback"]["edited"] is False


def test_feedback_needs_a_final_rejection_after_the_interviews(client):
    other = seed_interviewed(client, name="Lee Candidate")
    login_as(client, role="recruiter")
    assert client.post(feedback_url(other)).status_code == 409  # still interviewed
    assert client.get(feedback_url(other)).json()["can_prepare"] is False
    client.post(
        f"/api/applications/{other['application']}/decisions",
        json={"outcome": "hold", "reason": "Waiting for the budget to be confirmed."},
    )
    assert client.post(feedback_url(other)).status_code == 409  # a hold gets no feedback
    assert (
        client.put(feedback_url(other), json={"strengths": [], "development": []}).status_code
        == 404
    )
    assert client.post(feedback_url(other, "/approve")).status_code == 404


def test_regenerating_replaces_the_draft_and_unpublishes(client, rejected):
    client.post(feedback_url(rejected))
    client.post(feedback_url(rejected, "/approve"))
    assert status(rejected)["feedback"] is not None
    again = client.post(feedback_url(rejected))
    assert again.status_code == 201 and again.json()["status"] == "draft"
    assert status(rejected)["feedback"] is None
