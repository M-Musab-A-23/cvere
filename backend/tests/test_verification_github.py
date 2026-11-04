"""The three GitHub verifiers against a mocked GitHub API. No real network."""

import base64
from datetime import date

import httpx
import pytest
import respx

from agents.assessment.claims import extract_claims
from agents.verification.http import HttpClient, RateLimiter
from agents.verification.runner import default_verifiers, make_context, run_verifiers

API = "https://api.github.com"
TODAY = date(2026, 11, 4)
HEADERS = {"x-ratelimit-remaining": "50"}


def run(profile, github_url="https://github.com/ada", token="", mode="online", links=None):
    """Run the whole verifier set over a profile; returns (results by claim id, requests made)."""
    links = links if links is not None else [{"url": github_url, "kind": "code_repository"}]
    claims = extract_claims(profile, links)
    http = HttpClient(None, RateLimiter(0), httpx.Client(), resolve_hosts=False)
    log = []

    def fetch(url, headers=None):
        return http.get(url, headers, on_request=log.append)

    context = make_context(claims, TODAY, "Ada Lovelace", fetch, token)
    return run_verifiers(claims, context, mode, default_verifiers()), log


def github_user(created="2020-05-17", public=3):
    respx.get(f"{API}/users/ada").respond(
        200, json={"login": "ada", "created_at": f"{created}T10:00:00Z", "public_repos": public}
    )


def repo_list(*repos):
    respx.get(f"{API}/users/ada/repos").respond(200, json=list(repos), headers=HEADERS)


def repo(name, fork=False, owner="ada"):
    return {
        "name": name,
        "full_name": f"{owner}/{name}",
        "html_url": f"https://github.com/{owner}/{name}",
        "fork": fork,
        "pushed_at": "2026-10-01T00:00:00Z",
    }


def languages(name, **sizes):
    respx.get(f"{API}/repos/ada/{name}/languages").respond(200, json=sizes, headers=HEADERS)


def only(results, claim_id, verifier):
    return [r for r in results[claim_id] if r.verifier == verifier]


# ---------- profile ----------
@respx.mock
def test_profile_with_original_repos_is_supported_with_languages_and_dates():
    github_user()
    repo_list(repo("api"), repo("forked", fork=True), repo("site"))
    languages("api", Python=6000, HTML=1000)
    languages("site", JavaScript=3000)
    results, _ = run({})
    [result] = only(results, "link-github", "github_profile")
    assert result.verdict == "supported" and result.needs_network
    assert "2020-05-17" in result.evidence[0]["snippet"]
    assert "Python" in result.evidence[0]["snippet"]
    assert result.evidence[0]["url"] == "https://github.com/ada"


@respx.mock
def test_languages_are_counted_only_for_non_fork_repos():
    github_user()
    repo_list(repo("api"), repo("forked", fork=True))
    languages("api", Python=100)
    fork_route = respx.get(f"{API}/repos/ada/forked/languages").respond(200, json={"Rust": 9})
    run({})
    assert fork_route.call_count == 0


@respx.mock
def test_profile_with_no_original_repos_is_partly_supported():
    github_user(public=2)
    repo_list(repo("forked", fork=True))
    [result] = only(run({})[0], "link-github", "github_profile")
    assert result.verdict == "partly_supported"


@respx.mock
def test_profile_with_no_repos_at_all_is_partly_supported():
    github_user(public=0)
    repo_list()
    assert only(run({})[0], "link-github", "github_profile")[0].verdict == "partly_supported"


@respx.mock
def test_unknown_account_is_unverifiable_not_contradicted():
    respx.get(f"{API}/users/ada").respond(404, json={"message": "Not Found"})
    [result] = only(run({})[0], "link-github", "github_profile")
    assert result.verdict == "unverifiable" and "ada" in result.reason


@pytest.mark.parametrize("status", [403, 429])
@respx.mock
def test_rate_limited_profile_is_unverifiable_never_contradicted(status):
    respx.get(f"{API}/users/ada").respond(
        status, json={"message": "API rate limit exceeded"}, headers={"x-ratelimit-remaining": "0"}
    )
    [result] = only(run({})[0], "link-github", "github_profile")
    assert result.verdict == "unverifiable" and "rate limit" in result.reason.lower()


@respx.mock
def test_server_errors_and_network_failures_are_unverifiable():
    respx.get(f"{API}/users/ada").respond(500)
    assert only(run({})[0], "link-github", "github_profile")[0].verdict == "unverifiable"
    respx.get(f"{API}/users/ada").mock(side_effect=httpx.ConnectError("down"))
    assert only(run({})[0], "link-github", "github_profile")[0].verdict == "unverifiable"


@respx.mock
def test_after_the_limit_is_hit_no_further_github_request_is_made():
    route = respx.get(f"{API}/users/ada").respond(
        200,
        json={"login": "ada", "created_at": "2020-01-01T00:00:00Z", "public_repos": 1},
        headers={"x-ratelimit-remaining": "0"},
    )
    repos = respx.get(f"{API}/users/ada/repos").respond(200, json=[repo("api")])
    results, log = run({})
    assert route.call_count == 1 and repos.call_count == 0
    assert all(e["domain"] == "api.github.com" for e in log) and len(log) == 1
    assert only(results, "link-github", "github_profile")[0].verdict == "unverifiable"


@respx.mock
def test_token_is_sent_to_github_only_when_set():
    github_user()
    repo_list(repo("api"))
    languages("api", Python=1)
    route = respx.get(f"{API}/users/ada")
    route.respond(200, json={"created_at": "2020-01-01T00:00:00Z", "public_repos": 1})
    run({}, token="ghp_secret")
    assert route.calls.last.request.headers["authorization"] == "Bearer ghp_secret"
    run({}, token="")
    assert "authorization" not in route.calls.last.request.headers


@respx.mock
def test_requests_carry_nothing_about_the_candidate():
    github_user()
    repo_list(repo("api"))
    languages("api", Python=1)
    _, log = run({})
    assert log and all("Ada" not in str(e) and "Lovelace" not in str(e) for e in log)


@respx.mock
def test_offline_mode_makes_no_github_request():
    route = respx.get(f"{API}/users/ada").respond(200, json={})
    results, log = run({}, mode="offline")
    assert route.call_count == 0 and log == []
    assert "github_profile" not in {r.verifier for items in results.values() for r in items}


# ---------- repository ----------
PROJECT = {
    "projects": [
        {"name": "Shop", "link": "https://github.com/ada/shop", "technologies": ["Python"]}
    ]
}


def repo_facts(owner="ada", private=False):
    respx.get(f"{API}/repos/{owner}/shop").respond(
        200,
        json={
            "full_name": f"{owner}/shop",
            "private": private,
            "owner": {"login": owner},
            "pushed_at": "2026-09-30T08:00:00Z",
        },
        headers=HEADERS,
    )
    respx.get(f"{API}/repos/{owner}/shop/languages").respond(200, json={"Python": 5000})


def contributors(owner, people):
    respx.get(f"{API}/repos/{owner}/shop/contributors").respond(
        200, json=[{"login": login, "contributions": n} for login, n in people], headers=HEADERS
    )


def profile_only_ada():
    github_user()
    repo_list()


def repo_result(profile=PROJECT):
    profile_only_ada()
    return only(run(profile)[0], "proj-0", "github_repo")[0]


@respx.mock
def test_own_repo_with_commits_is_supported():
    repo_facts()
    contributors("ada", [("ada", 42), ("bob", 3)])
    result = repo_result()
    assert result.verdict == "supported" and "42" in result.reason
    snippet = result.evidence[0]["snippet"]
    assert "2026-09-30" in snippet and "Python" in snippet  # last push and languages


@respx.mock
def test_contributor_to_someone_elses_repo_is_supported():
    repo_facts(owner="acme")
    respx.get(f"{API}/repos/acme/shop").respond(
        200, json={"full_name": "acme/shop", "private": False, "owner": {"login": "acme"}}
    )
    contributors("acme", [("acme", 90), ("ada", 4)])
    respx.get(f"{API}/repos/acme/shop/languages").respond(200, json={})
    claims = {"projects": [{"name": "Shop", "link": "https://github.com/acme/shop"}]}
    assert repo_result(claims).verdict == "supported"


@respx.mock
def test_owner_without_counted_commits_is_partly_supported():
    repo_facts()
    respx.get(f"{API}/repos/ada/shop/contributors").respond(204)
    assert repo_result().verdict == "partly_supported"


@respx.mock
def test_not_the_owner_and_not_a_contributor_of_a_complete_list_is_a_flag_not_a_contradiction():
    repo_facts(owner="pallets")
    respx.get(f"{API}/repos/pallets/shop").respond(
        200, json={"full_name": "pallets/shop", "private": False, "owner": {"login": "pallets"}}
    )
    contributors("pallets", [("alice", 100 - i) for i in range(1)] + [("bob", 5)])
    claims = {"projects": [{"name": "My project", "link": "https://github.com/pallets/shop"}]}
    result = repo_result(claims)
    assert result.verdict == "unverifiable"
    assert result.reason == (
        "Ownership not confirmed: candidate is not listed as owner or contributor"
    )
    assert result.flags == ["ownership_check"]
    assert "ada is not one of them" in result.evidence[0]["snippet"]


@respx.mock
def test_a_full_contributor_page_is_incomplete_so_unverifiable():
    respx.get(f"{API}/repos/pallets/shop").respond(
        200, json={"full_name": "pallets/shop", "private": False, "owner": {"login": "pallets"}}
    )
    contributors("pallets", [(f"user{i}", 1) for i in range(100)])
    claims = {"projects": [{"name": "Shop", "link": "https://github.com/pallets/shop"}]}
    result = repo_result(claims)
    assert result.verdict == "unverifiable" and "incomplete" in result.reason


@respx.mock
def test_missing_or_private_repos_are_unverifiable():
    respx.get(f"{API}/repos/ada/shop").respond(404, json={"message": "Not Found"})
    assert repo_result().verdict == "unverifiable"
    respx.get(f"{API}/repos/ada/shop").respond(
        200, json={"full_name": "ada/shop", "private": True, "owner": {"login": "ada"}}
    )
    assert repo_result().verdict == "unverifiable"


@respx.mock
def test_rate_limit_and_failures_on_a_repo_are_never_contradicted():
    respx.get(f"{API}/repos/ada/shop").respond(
        403, json={"message": "rate limit"}, headers={"x-ratelimit-remaining": "0"}
    )
    assert repo_result().verdict == "unverifiable"
    respx.get(f"{API}/repos/ada/shop").mock(side_effect=httpx.ReadTimeout("slow"))
    assert repo_result().verdict == "unverifiable"


@respx.mock
def test_contributor_list_too_large_to_fetch_leaves_a_stranger_repo_unverifiable():
    respx.get(f"{API}/repos/pallets/shop").respond(
        200, json={"full_name": "pallets/shop", "private": False, "owner": {"login": "pallets"}}
    )
    respx.get(f"{API}/repos/pallets/shop/contributors").respond(
        403, json={"message": "The history or contributor list is too large to list contributors"}
    )
    claims = {"projects": [{"name": "Shop", "link": "https://github.com/pallets/shop"}]}
    assert repo_result(claims).verdict == "unverifiable"


@respx.mock
def test_without_a_github_username_no_repo_request_is_made():
    route = respx.get(f"{API}/repos/ada/shop").respond(200, json={})
    results, log = run(PROJECT, links=[])
    [result] = only(results, "proj-0", "github_repo")
    assert result.verdict == "unverifiable" and "profile" in result.reason
    assert route.call_count == 0 and log == []


# ---------- skills from code ----------
def encoded(text):
    return {"encoding": "base64", "content": base64.b64encode(text.encode()).decode()}


def skill_profile(*skills):
    return {"skills": list(skills)}


def two_repos():
    github_user()
    repo_list(repo("api"), repo("site"))
    languages("api", Python=20480, Shell=10)
    languages("site", JavaScript=3000, HTML=500)


def no_dependency_files():
    for name in ("api", "site"):
        for path in ("requirements.txt", "pyproject.toml", "package.json"):
            respx.get(f"{API}/repos/ada/{name}/contents/{path}").respond(404)


@respx.mock
def test_a_language_in_the_candidates_repos_supports_the_skill_with_a_repo_link():
    two_repos()
    results, _ = run(skill_profile("Python", "JS", "HTML/CSS"))
    for claim_id in ("skill-python", "skill-js", "skill-html-css"):
        [result] = only(results, claim_id, "skill_from_code")
        assert result.verdict == "supported", claim_id
        assert result.evidence[0]["url"].startswith("https://github.com/ada/")
    assert "20 KB" in only(results, "skill-python", "skill_from_code")[0].evidence[0]["snippet"]


@respx.mock
def test_a_framework_in_a_dependency_file_supports_the_skill():
    two_repos()
    no_dependency_files()
    respx.get(f"{API}/repos/ada/api/contents/requirements.txt").respond(
        200,
        json={
            **encoded("Flask==3.0\nscikit_learn>=1.4\nFlask-SQLAlchemy\n"),
            "html_url": "https://github.com/ada/api/blob/main/requirements.txt",
        },
    )
    respx.get(f"{API}/repos/ada/site/contents/package.json").respond(
        200, json=encoded('{"dependencies": {"react": "^18", "react-dom": "^18"}}')
    )
    results, _ = run(skill_profile("Flask", "Scikit-learn", "React", "SQLAlchemy", "Vue"))
    flask = only(results, "skill-flask", "skill_from_code")[0]
    assert flask.verdict == "supported" and "requirements.txt" in flask.reason
    assert flask.evidence[0]["url"].endswith("requirements.txt")
    assert only(results, "skill-scikit-learn", "skill_from_code")[0].verdict == "supported"
    assert only(results, "skill-react", "skill_from_code")[0].verdict == "supported"
    # "Flask-SQLAlchemy" is a different package from SQLAlchemy
    assert only(results, "skill-sqlalchemy", "skill_from_code")[0].verdict == "unverifiable"
    assert only(results, "skill-vue", "skill_from_code")[0].verdict == "unverifiable"


@respx.mock
def test_absence_in_the_code_is_unverifiable_never_contradicted():
    two_repos()
    no_dependency_files()
    [result] = only(run(skill_profile("Teamwork"))[0], "skill-teamwork", "skill_from_code")
    assert result.verdict == "unverifiable" and "does not contradict" in result.reason


@respx.mock
def test_dependency_files_are_read_once_and_only_for_five_repos():
    github_user()
    names = [f"r{i}" for i in range(8)]
    repo_list(*(repo(n) for n in names))
    for n in names:
        languages(n, Go=1)
        for path in ("requirements.txt", "pyproject.toml", "package.json"):
            respx.get(f"{API}/repos/ada/{n}/contents/{path}").respond(404)
    _, log = run(skill_profile("Django", "Celery", "Redis"))
    reads = [e for e in log if "/contents/" in e["path"]]
    assert len(reads) == 5 * 3


@respx.mock
def test_skills_are_not_checked_without_a_found_github_profile():
    respx.get(f"{API}/users/ada").respond(404)
    results, _ = run(skill_profile("Python"))
    assert "skill-python" not in results or not only(results, "skill-python", "skill_from_code")


@respx.mock
def test_the_skill_check_makes_no_request_when_offline():
    two_repos()
    results, log = run(skill_profile("Python"), mode="offline")
    assert log == [] and "skill-python" not in results
