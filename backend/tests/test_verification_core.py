"""The merge table, the runner and modes, the date verifier and the confidence rules."""

from datetime import date

import pytest

from agents.assessment.agents import DimResult, SectionResult
from agents.assessment.aggregate import EXTERNAL_SUPPORT_CONFIDENCE, Evidence, aggregate
from agents.assessment.claims import Claim, extract_claims
from agents.assessment.corroborate import Corroboration
from agents.verification.base import VerificationResult, VerifyContext, unverifiable
from agents.verification.dates import DateConsistencyVerifier
from agents.verification.http import FetchError
from agents.verification.merge import best_result, merge
from agents.verification.runner import (
    count_results,
    default_verifiers,
    make_context,
    run_verifiers,
    selected,
)

TODAY = date(2026, 11, 4)


def internal(verdict, confidence=0.5, reason="from the CV"):
    return Corroboration(verdict, confidence, reason)


def result(verdict, name="checker", network=True, confidence=0.9, reason="found it"):
    return VerificationResult(
        verdict, confidence, reason, verifier=name, needs_network=network, notes=[]
    )


# ---------- merge table ----------
@pytest.mark.parametrize("start", ["supported", "partly_supported", "unverifiable", "contradicted"])
def test_external_contradicted_beats_everything(start):
    merged = merge(internal(start), [result("contradicted", reason="owner differs")])
    assert merged.verdict == "contradicted" and merged.reason == "owner differs"
    assert not merged.externally_supported


@pytest.mark.parametrize("start", ["supported", "partly_supported", "unverifiable", "contradicted"])
def test_external_supported_beats_internal(start):
    merged = merge(internal(start), [result("supported")])
    assert merged.verdict == "supported" and merged.externally_supported
    assert merged.confidence == 0.9


def test_an_offline_support_does_not_count_as_external():
    merged = merge(internal("unverifiable"), [result("supported", network=False)])
    assert merged.verdict == "supported" and not merged.externally_supported


@pytest.mark.parametrize(
    ("start", "expected"),
    [
        ("supported", "supported"),
        ("partly_supported", "partly_supported"),
        ("unverifiable", "partly_supported"),
        ("contradicted", "contradicted"),
    ],
)
def test_external_partly_supported_only_lifts_weaker_verdicts(start, expected):
    assert merge(internal(start), [result("partly_supported")]).verdict == expected


@pytest.mark.parametrize("start", ["supported", "partly_supported", "unverifiable", "contradicted"])
def test_external_unverifiable_never_changes_the_verdict(start):
    original = internal(start, 0.6, "from the CV")
    merged = merge(original, [result("unverifiable", reason="blocked")])
    assert merged.verdict == start and merged.confidence == 0.6 and merged.reason == "from the CV"


def test_a_failed_check_is_never_a_contradiction():
    merged = merge(internal("supported"), [unverifiable("GitHub rate limit reached")])
    assert merged.verdict == "supported"


def test_every_source_stays_on_record():
    merged = merge(
        internal("unverifiable"),
        [
            result("unverifiable", name="a"),
            result("supported", name="b"),
            result("partly_supported", name="a"),
        ],
    )
    assert merged.verified_by == ["cv_internal", "a", "b"]
    assert [v["verifier"] for v in merged.verifications] == ["a", "b", "a"]
    assert "Previously unverifiable from the CV alone" in merged.notes


def test_no_results_leaves_the_internal_verdict_untouched():
    original = internal("supported")
    assert merge(original, []) is original


def test_contradiction_outranks_support_between_verifiers():
    results = [result("supported", confidence=0.99), result("contradicted", confidence=0.5)]
    assert best_result(results).verdict == "contradicted"
    assert merge(internal("unverifiable"), results).verdict == "contradicted"


def test_best_result_prefers_confidence_within_a_verdict():
    low, high = result("supported", confidence=0.5), result("supported", confidence=0.95)
    assert best_result([low, high]) is high


def test_verifier_notes_are_carried_over_once():
    r = result("unverifiable", network=False)
    r.notes = ["Dates overlap with exp-1"]
    merged = merge(Corroboration("unverifiable", 0.3, "x", notes=["Dates overlap with exp-1"]), [r])
    assert merged.notes.count("Dates overlap with exp-1") == 1


# ---------- confidence in aggregation ----------
DIM = {"key": "python", "name": "Python", "weight": 1.0}


def section(*cited):
    return SectionResult("experience", "llm", [DimResult("python", 4, list(cited), "ok")])


def confidence(evidence, cited=("a",)):
    return aggregate([DIM], [section(*cited)], evidence).outcomes[0].confidence


def test_a_claim_an_outside_source_supported_counts_for_at_least_point_eight():
    assert (
        confidence({"a": Evidence("supported", 0.3, external=True)}) == EXTERNAL_SUPPORT_CONFIDENCE
    )
    assert confidence({"a": Evidence("supported", 0.95, external=True)}) == 0.95


def test_an_internal_support_keeps_its_own_confidence():
    assert confidence({"a": Evidence("supported", 0.3)}) == 0.3
    assert confidence({"a": Evidence("supported", 0.3, external=False)}) == 0.3


def test_the_unverifiable_penalty_applies_only_to_what_is_still_unverifiable():
    assert confidence({"a": Evidence("unverifiable", 0.5)}) == 0.3
    # supported after verification: no penalty, and lifted to the external floor
    assert confidence({"a": Evidence("supported", 0.5, external=True)}) == 0.8
    # one supported claim among the cited ones means not all are unverifiable: no penalty
    mixed = {"a": Evidence("unverifiable", 0.4), "b": Evidence("supported", 0.8, external=True)}
    assert confidence(mixed, ("a", "b")) == 0.6


def test_external_floor_does_not_apply_to_other_verdicts():
    assert confidence({"a": Evidence("partly_supported", 0.4, external=True)}) == 0.4


# ---------- date verifier ----------
def check(entry, kind="experience"):
    claims = extract_claims({kind: [entry]} if kind != "education" else {"education": [entry]})
    ctx = VerifyContext(claims=claims, today=TODAY)
    return DateConsistencyVerifier().verify(claims[0], ctx)


def test_date_verifier_needs_no_network_and_covers_education_and_experience():
    verifier = DateConsistencyVerifier()
    assert verifier.needs_network is False
    claims = extract_claims(
        {"education": [{"institution": "U"}], "experience": [{"title": "Dev"}], "skills": ["Go"]}
    )
    assert [verifier.applies_to(c) for c in claims] == [True, True, False]


def test_date_verifier_contradicts_only_on_positive_evidence():
    assert check({"title": "Dev", "start": "2022", "end": "2020"}).verdict == "contradicted"
    assert check({"title": "Dev", "start": "2024", "end": "2027"}).verdict == "contradicted"
    assert check({"title": "Dev", "start": "2024"}).verdict == "partly_supported"
    assert check({"title": "Dev", "start": "2020", "end": "2022"}).verdict == "unverifiable"
    expected = check({"institution": "U", "start": "2023", "end": "2027"}, "education")
    assert expected.verdict == "partly_supported"


# ---------- runner and modes ----------
class Spy:
    def __init__(self, name, network, outcome="supported", kinds=("skill",)):
        self.name, self.needs_network, self.kinds, self.calls = name, network, kinds, 0
        self.outcome = outcome

    def applies_to(self, claim):
        return claim.kind in self.kinds

    def verify(self, claim, context):
        self.calls += 1
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return None if self.outcome is None else VerificationResult(self.outcome, 0.9, "spy")


def skill_claims():
    return extract_claims({"skills": ["Python"]})


def run(mode, verifiers, fetch=lambda url, headers=None: None):
    claims = skill_claims()
    return run_verifiers(claims, make_context(claims, TODAY, fetch=fetch), mode, verifiers)


def test_mode_off_runs_nothing():
    local, remote = Spy("local", False), Spy("remote", True)
    assert run("off", [local, remote]) == {}
    assert local.calls == remote.calls == 0


def test_mode_offline_runs_only_checks_that_need_no_network():
    local, remote = Spy("local", False), Spy("remote", True)
    out = run("offline", [local, remote])
    assert (local.calls, remote.calls) == (1, 0)
    assert [r.verifier for r in out["skill-python"]] == ["local"]


def test_mode_online_runs_everything_in_order():
    local, remote = Spy("local", False), Spy("remote", True)
    out = run("online", [remote, local])
    assert [r.verifier for r in out["skill-python"]] == ["remote", "local"]
    assert out["skill-python"][0].needs_network is True


def test_online_without_a_way_to_fetch_falls_back_to_offline_checks():
    local, remote = Spy("local", False), Spy("remote", True)
    claims = skill_claims()
    out = run_verifiers(claims, make_context(claims, TODAY), "online", [local, remote])
    assert remote.calls == 0 and "skill-python" in out
    assert [v.name for v in selected([local, remote], "online", False)] == ["local"]


def test_unknown_mode_is_refused():
    with pytest.raises(ValueError):
        run("sometimes", [])


def test_a_verifier_returning_none_leaves_no_record():
    assert run("online", [Spy("quiet", True, outcome=None)]) == {}


def test_a_failing_verifier_gives_unverifiable_never_contradicted():
    for error in (FetchError("The request timed out"), RuntimeError("boom"), KeyError("x")):
        out = run("online", [Spy("flaky", True, outcome=error)])
        item = out["skill-python"][0]
        assert item.verdict == "unverifiable" and item.reason
    assert out["skill-python"][0].verifier == "flaky"
    assert (
        "boom"
        not in run("online", [Spy("x", True, outcome=RuntimeError("boom"))])["skill-python"][
            0
        ].reason
    )


def test_request_logging_knows_which_verifier_asked():
    seen = []

    class Asks(Spy):
        def verify(self, claim, context):
            seen.append(context.current_verifier)
            return None

    run("online", [Asks("asker", True)])
    assert seen == ["asker"]


def test_counts_by_verdict_and_externally_supported_claims():
    out = {
        "a": [result("supported", network=True), result("unverifiable", network=False)],
        "b": [result("supported", network=False)],
        "c": [result("contradicted"), result("partly_supported")],
    }
    assert count_results(out) == {
        "supported": 2,
        "partly_supported": 1,
        "contradicted": 1,
        "unverifiable": 1,
        "checks": 5,
        "externally_supported": 1,
    }


def test_default_verifiers_declare_their_network_need():
    assert {v.name for v in default_verifiers() if not v.needs_network} >= {
        "date_consistency",
        "linkedin",
    }


def test_linkedin_is_always_unverifiable_even_offline():
    claims = extract_claims(
        {"links": [{"url": "https://www.linkedin.com/in/ada", "kind": "linkedin"}]}
    )
    out = run_verifiers(claims, make_context(claims, TODAY), "offline")
    item = out[claims[0].id][0]
    assert (
        item.verdict == "unverifiable" and item.reason == "LinkedIn cannot be checked automatically"
    )


def test_claim_is_a_plain_dataclass_the_verifiers_can_read():
    assert Claim(id="x", kind="skill", section="skills", text="t").meta == {}


# ---------- storage ----------
def test_verified_by_reads_an_m4_plain_string_as_a_one_item_list():
    from backend.app.db import Base, engine
    from backend.app.models import EvidenceRecord

    Base.metadata.create_all(bind=engine)
    column = EvidenceRecord.__table__.c.verified_by.type
    assert column.process_result_value("cv_internal", None) == ["cv_internal"]
    assert column.process_result_value('["cv_internal", "github_repo"]', None) == [
        "cv_internal",
        "github_repo",
    ]
    assert column.process_result_value(None, None) == []
    assert column.process_bind_param(["a", "b"], None) == '["a", "b"]'
