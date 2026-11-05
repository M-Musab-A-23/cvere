"""Link liveness, certificate and publication verifiers against mocked pages. No real network."""

from datetime import date

import httpx
import pytest
import respx

from agents.assessment.claims import extract_claims
from agents.verification.http import HttpClient, RateLimiter
from agents.verification.pages import (
    html_text,
    mentions,
    name_matches,
    shares_a_name_word,
)
from agents.verification.publication import find_arxiv_id, find_doi, title_overlap
from agents.verification.runner import default_verifiers, make_context, run_verifiers

TODAY = date(2026, 11, 4)
NAME = "Muhammad Musab Abdullah"


def run(profile, links=None, name=NAME, mode="online"):
    claims = extract_claims(profile, links or [])
    http = HttpClient(None, RateLimiter(0), httpx.Client(), resolve_hosts=False)
    log = []
    context = make_context(
        claims, TODAY, name, lambda url, headers=None: http.get(url, headers, on_request=log.append)
    )
    return run_verifiers(claims, context, mode, default_verifiers()), log


def one(results, claim_id, verifier):
    [item] = [r for r in results.get(claim_id, []) if r.verifier == verifier]
    return item


def page(title="", body=""):
    return f"<html><head><title>{title}</title></head><body>{body}</body></html>"


# ---------- helpers ----------
def test_html_text_drops_scripts_and_reads_the_title():
    title, text = html_text(
        "<title> My  Shop </title><script>var secret=1</script><p>Hello <b>world</b></p>"
    )
    assert title == "My Shop" and text == "Hello world"


def test_mentions_ignores_case_and_punctuation_but_needs_whole_words():
    assert mentions("Shop-API", "Welcome to the shop api demo")
    assert mentions("my project!", "This is MY PROJECT.")
    assert not mentions("Shop", "Workshop notes")


def test_name_matching_handles_reordering_and_initials():
    assert name_matches(NAME, "Awarded to Muhammad Musab Abdullah on 3 May")
    assert name_matches(NAME, "Abdullah, Muhammad Musab")
    assert name_matches(NAME, "M. Musab Abdullah")
    assert name_matches(NAME, "Musab Abdullah")
    assert name_matches("Muhammad Abdullah", "M. Abdullah")
    assert name_matches("M Abdullah", "Muhammad Abdullah")
    assert not name_matches(NAME, "Muhammad Ali")
    assert not name_matches(NAME, "Abdullah")
    assert not name_matches(NAME, "Musab " + "filler " * 12 + "Abdullah")
    assert not name_matches("", "anything")


def test_shares_a_name_word():
    assert shares_a_name_word("Sara Khan", NAME) is False
    assert shares_a_name_word("Sara Abdullah", NAME) is True


def test_identifier_extraction():
    assert find_doi("see https://doi.org/10.1145/3292500.3330701.") == "10.1145/3292500.3330701"
    assert find_doi("no identifier here") is None
    assert find_arxiv_id("https://arxiv.org/abs/1706.03762v5") == "1706.03762"
    assert find_arxiv_id("arXiv:2101.00001") == "2101.00001"
    assert find_arxiv_id("nothing") is None
    assert title_overlap("Attention is all you need", "Attention Is All You Need") == 1.0
    assert title_overlap("Attention is all you need", "Protein folding at scale") < 0.2


# ---------- link liveness ----------
SHOP = {"projects": [{"name": "Shop API", "link": "https://shop.example.com/demo"}]}


@respx.mock
def test_project_page_that_mentions_the_name_is_supported():
    respx.get("https://shop.example.com/demo").respond(
        200, html=page("Shop API — demo", "<p>Try the shop api</p>")
    )
    result = one(run(SHOP)[0], "proj-0", "link_liveness")
    assert result.verdict == "supported" and result.needs_network
    assert result.evidence[0]["url"] == "https://shop.example.com/demo"


@respx.mock
def test_name_beyond_the_first_5kb_does_not_count():
    respx.get("https://shop.example.com/demo").respond(
        200, html=page("Home", "<p>" + "lorem " * 1500 + "Shop API</p>")
    )
    assert one(run(SHOP)[0], "proj-0", "link_liveness").verdict == "partly_supported"


@respx.mock
def test_reachable_page_without_the_name_is_partly_supported():
    respx.get("https://shop.example.com/demo").respond(200, html=page("Other", "<p>x</p>"))
    assert one(run(SHOP)[0], "proj-0", "link_liveness").verdict == "partly_supported"


@respx.mock
def test_missing_blocked_or_down_pages_are_unverifiable_not_contradicted():
    for outcome in (404, 403, 500):
        respx.get("https://shop.example.com/demo").respond(outcome)
        assert one(run(SHOP)[0], "proj-0", "link_liveness").verdict == "unverifiable"
    respx.get("https://shop.example.com/demo").mock(side_effect=httpx.ConnectError("down"))
    assert one(run(SHOP)[0], "proj-0", "link_liveness").verdict == "unverifiable"
    respx.get("https://shop.example.com/demo").mock(side_effect=httpx.ReadTimeout("slow"))
    assert one(run(SHOP)[0], "proj-0", "link_liveness").verdict == "unverifiable"


@respx.mock
def test_portfolio_link_claims_are_checked_and_use_the_project_that_points_at_them():
    respx.get("https://me.example.dev/").respond(200, html=page("Portfolio", "<p>Shop API</p>"))
    profile = {"projects": [{"name": "Shop API", "link": "https://me.example.dev/"}]}
    results, _ = run(profile, [{"url": "https://me.example.dev/", "kind": "portfolio"}])
    link_claim = next(c for c in results if c.startswith("link-"))
    assert one(results, link_claim, "link_liveness").verdict == "supported"


@respx.mock
def test_a_portfolio_with_no_project_to_look_for_is_only_partly_supported():
    respx.get("https://me.example.dev/").respond(200, html=page("Portfolio"))
    results, _ = run({}, [{"url": "https://me.example.dev/", "kind": "portfolio"}])
    assert one(results, "link-example", "link_liveness").verdict == "partly_supported"


@respx.mock
def test_github_and_linkedin_links_are_not_fetched_by_the_liveness_check():
    route = respx.get(url__regex=r"https://(www\.)?(github|linkedin)\.com/.*").respond(200)
    links = [
        {"url": "https://www.linkedin.com/in/ada", "kind": "linkedin"},
        {"url": "https://github.com/ada/tool", "kind": "code_repository"},
    ]
    results, log = run({}, links, mode="online")
    assert route.call_count == 0
    assert all("link_liveness" not in {r.verifier for r in rs} for rs in results.values())
    assert one(results, "link-linkedin", "linkedin").reason == (
        "LinkedIn cannot be checked automatically"
    )


@respx.mock
def test_doi_and_arxiv_links_are_not_fetched_by_the_liveness_check():
    route = respx.get(url__regex=r"https://((dx\.)?doi\.org|(www\.)?arxiv\.org)/.*").respond(200)
    links = [
        {"url": "https://doi.org/10.1000/xyz", "kind": "portfolio"},
        {"url": "https://dx.doi.org/10.1000/abc", "kind": "portfolio"},
        {"url": "https://arxiv.org/abs/2101.00001", "kind": "portfolio"},
        {"url": "https://www.arxiv.org/abs/2101.00002", "kind": "portfolio"},
    ]
    profile = {"projects": [{"name": "Paper code", "link": "https://doi.org/10.1000/xyz"}]}
    results, log = run(profile, links)
    assert route.call_count == 0 and log == []
    assert all("link_liveness" not in {r.verifier for r in rs} for rs in results.values())


@respx.mock
def test_other_hosts_that_only_contain_doi_or_arxiv_are_still_checked():
    respx.get("https://notdoi.org.example.com/x").respond(200, html=page("Shop API", ""))
    profile = {"projects": [{"name": "Shop API", "link": "https://notdoi.org.example.com/x"}]}
    assert one(run(profile)[0], "proj-0", "link_liveness").verdict == "supported"


@respx.mock
def test_private_addresses_in_a_cv_link_are_never_requested():
    route = respx.get("http://127.0.0.1/admin").respond(200)
    profile = {"projects": [{"name": "Admin", "link": "http://127.0.0.1/admin"}]}
    results, log = run(profile)
    assert route.call_count == 0
    assert one(results, "proj-0", "link_liveness").verdict == "unverifiable"
    # the guard in the shared client refuses it, and the refused attempt is logged
    assert log and log[0]["status"] is None


# ---------- certificates ----------
CERT = {
    "certifications": [
        {
            "name": "Machine Learning Specialization",
            "issuer": "Coursera",
            "link": "https://www.coursera.org/verify/ABC123",
        }
    ]
}


@respx.mock
def test_coursera_page_with_the_certification_and_the_candidate_is_supported():
    respx.get("https://www.coursera.org/verify/ABC123").respond(
        200,
        html=page(
            "Coursera | Verify",
            "<p>Musab Abdullah has successfully completed the online, non-credit "
            "Machine Learning Specialization</p>",
        ),
    )
    result = one(run(CERT)[0], "cert-0", "certificate")
    assert result.verdict == "supported" and "Coursera" in result.reason


@respx.mock
def test_credly_page_is_read_with_the_issuer_pattern():
    respx.get("https://www.credly.com/badges/xyz").respond(
        200, html=page("Badge", "Machine Learning Specialization. Issued to Abdullah, Muhammad M.")
    )
    cert = {
        "certifications": [
            {**CERT["certifications"][0], "link": "https://www.credly.com/badges/xyz"}
        ]
    }
    assert one(run(cert)[0], "cert-0", "certificate").verdict == "supported"


@respx.mock
def test_generic_page_with_fuzzy_certification_name_is_supported():
    respx.get("https://certs.example.org/c/9").respond(
        200,
        html=page(
            "Certificate",
            "Certificate of completion: Specialization in Machine Learning. Awarded to M. Abdullah",
        ),
    )
    cert = {
        "certifications": [
            {"name": "Machine Learning Specialization", "link": "https://certs.example.org/c/9"}
        ]
    }
    assert one(run(cert)[0], "cert-0", "certificate").verdict == "supported"


@respx.mock
def test_a_different_full_name_on_the_page_is_contradicted():
    respx.get("https://www.coursera.org/verify/ABC123").respond(
        200,
        html=page(
            "Verify",
            "<p>Priya Raman has successfully completed Machine Learning Specialization</p>",
        ),
    )
    result = one(run(CERT)[0], "cert-0", "certificate")
    assert result.verdict == "contradicted" and "Priya Raman" in result.reason


@respx.mock
def test_a_partly_matching_name_is_not_a_contradiction():
    respx.get("https://certs.example.org/c/1").respond(
        200, html=page("Cert", "Awarded to Sara Abdullah for Machine Learning Specialization")
    )
    cert = {
        "certifications": [
            {"name": "Machine Learning Specialization", "link": "https://certs.example.org/c/1"}
        ]
    }
    assert one(run(cert)[0], "cert-0", "certificate").verdict == "unverifiable"


@respx.mock
def test_other_people_mentioned_without_a_holder_cue_are_not_a_contradiction():
    respx.get("https://certs.example.org/c/2").respond(
        200, html=page("Cert", "Machine Learning Specialization taught by Andrew Ng")
    )
    cert = {
        "certifications": [
            {"name": "Machine Learning Specialization", "link": "https://certs.example.org/c/2"}
        ]
    }
    assert one(run(cert)[0], "cert-0", "certificate").verdict == "unverifiable"


@respx.mock
def test_certificate_page_about_something_else_is_unverifiable_even_with_another_name():
    respx.get("https://certs.example.org/c/3").respond(
        200, html=page("Cert", "Awarded to Priya Raman for Welding Basics")
    )
    cert = {
        "certifications": [
            {"name": "Machine Learning Specialization", "link": "https://certs.example.org/c/3"}
        ]
    }
    assert one(run(cert)[0], "cert-0", "certificate").verdict == "unverifiable"


@respx.mock
def test_unreachable_or_blocked_certificate_pages_are_unverifiable():
    respx.get("https://www.coursera.org/verify/ABC123").respond(403)
    assert one(run(CERT)[0], "cert-0", "certificate").verdict == "unverifiable"
    respx.get("https://www.coursera.org/verify/ABC123").mock(side_effect=httpx.ConnectError("x"))
    assert one(run(CERT)[0], "cert-0", "certificate").verdict == "unverifiable"


@respx.mock
def test_the_candidates_name_is_never_sent_when_checking_a_certificate():
    route = respx.get("https://www.coursera.org/verify/ABC123").respond(200, html=page("x"))
    _, log = run(CERT)
    request = route.calls.last.request
    assert (
        "abdullah" not in str(request.url).lower() and "musab" not in str(request.headers).lower()
    )
    assert all("abdullah" not in str(entry).lower() for entry in log)


def test_certification_without_a_link_is_not_checked():
    results, log = run({"certifications": [{"name": "X"}]})
    assert "certificate" not in {r.verifier for rs in results.values() for r in rs} and log == []


# ---------- publications ----------
PAPER = {
    "publications": [
        {
            "title": "Attention Is All You Need",
            "venue": "NeurIPS",
            "year": "2017",
            "link": "https://doi.org/10.48550/arXiv.1706.03762",
        }
    ]
}


def crossref(title, authors):
    return {
        "message": {"title": [title], "author": [{"given": g, "family": f} for g, f in authors]}
    }


@respx.mock
def test_doi_with_matching_title_and_surname_is_supported():
    respx.get("https://api.crossref.org/works/10.48550/arXiv.1706.03762").respond(
        200,
        json=crossref("Attention Is All You Need", [("Ashish", "Vaswani"), ("Musab", "Abdullah")]),
    )
    result = one(run(PAPER)[0], "pub-0", "publication")
    assert result.verdict == "supported" and result.evidence[0]["url"].startswith(
        "https://doi.org/"
    )


@respx.mock
def test_matching_title_without_the_candidates_surname_is_unverifiable():
    respx.get("https://api.crossref.org/works/10.48550/arXiv.1706.03762").respond(
        200, json=crossref("Attention Is All You Need", [("Ashish", "Vaswani")])
    )
    result = one(run(PAPER)[0], "pub-0", "publication")
    assert result.verdict == "unverifiable" and "surname" in result.reason


@respx.mock
def test_doi_that_resolves_to_a_different_work_is_contradicted():
    respx.get("https://api.crossref.org/works/10.48550/arXiv.1706.03762").respond(
        200, json=crossref("Soil moisture in alpine meadows", [("Musab", "Abdullah")])
    )
    result = one(run(PAPER)[0], "pub-0", "publication")
    assert result.verdict == "contradicted" and "different work" in result.reason


@respx.mock
def test_a_somewhat_similar_title_is_unverifiable():
    respx.get("https://api.crossref.org/works/10.48550/arXiv.1706.03762").respond(
        200, json=crossref("Attention in neural machine translation systems", [("M", "Abdullah")])
    )
    assert one(run(PAPER)[0], "pub-0", "publication").verdict == "unverifiable"


@respx.mock
def test_unknown_doi_and_server_errors_are_unverifiable():
    respx.get("https://api.crossref.org/works/10.48550/arXiv.1706.03762").respond(404)
    assert one(run(PAPER)[0], "pub-0", "publication").verdict == "unverifiable"
    respx.get("https://api.crossref.org/works/10.48550/arXiv.1706.03762").respond(503)
    assert one(run(PAPER)[0], "pub-0", "publication").verdict == "unverifiable"
    respx.get("https://api.crossref.org/works/10.48550/arXiv.1706.03762").respond(
        200, text="not json"
    )
    assert one(run(PAPER)[0], "pub-0", "publication").verdict == "unverifiable"


ATOM = """<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom"><entry>
<title>{title}</title><author><name>{a}</name></author><author><name>Ashish Vaswani</name></author>
</entry></feed>"""


@respx.mock
def test_arxiv_id_with_matching_title_and_surname_is_supported():
    respx.get("https://export.arxiv.org/api/query").respond(
        200, text=ATOM.format(title="Attention Is All\n  You Need", a="Musab Abdullah")
    )
    paper = {
        "publications": [
            {"title": "Attention is all you need", "link": "https://arxiv.org/abs/1706.03762"}
        ]
    }
    result = one(run(paper)[0], "pub-0", "publication")
    assert result.verdict == "supported" and "arXiv" in result.reason


@respx.mock
def test_arxiv_unknown_id_or_broken_xml_is_unverifiable():
    paper = {"publications": [{"title": "Attention is all you need", "link": "arXiv:1706.03762"}]}
    respx.get("https://export.arxiv.org/api/query").respond(
        200, text=ATOM.format(title="Error", a="x")
    )
    assert one(run(paper)[0], "pub-0", "publication").verdict == "unverifiable"
    respx.get("https://export.arxiv.org/api/query").respond(200, text="<feed")
    assert one(run(paper)[0], "pub-0", "publication").verdict == "unverifiable"


@respx.mock
@pytest.mark.parametrize(
    "doctype",
    [
        # entity expansion (billion laughs)
        '<!DOCTYPE feed [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;">]>',
        # an external entity that would read a local file
        '<!DOCTYPE feed [<!ENTITY x SYSTEM "file:///etc/passwd">]>',
    ],
)
def test_an_arxiv_reply_with_entities_is_refused_unparsed(doctype):
    paper = {"publications": [{"title": "Attention is all you need", "link": "arXiv:1706.03762"}]}
    body = ATOM.format(title="Attention Is All You Need &b;", a="Musab Abdullah")
    body = body.replace('<?xml version="1.0"?>', '<?xml version="1.0"?>' + doctype)
    respx.get("https://export.arxiv.org/api/query").respond(200, text=body)
    result = one(run(paper)[0], "pub-0", "publication")
    assert result.verdict == "unverifiable"


@respx.mock
def test_publication_without_an_identifier_makes_no_request_and_is_unverifiable():
    results, log = run({"publications": [{"title": "A study of things", "venue": "Journal"}]})
    assert log == []
    result = one(results, "pub-0", "publication")
    assert result.verdict == "unverifiable" and "DOI" in result.reason


@respx.mock
def test_the_candidates_name_is_not_sent_to_crossref():
    route = respx.get("https://api.crossref.org/works/10.48550/arXiv.1706.03762").respond(
        200, json=crossref("Attention Is All You Need", [("Musab", "Abdullah")])
    )
    run(PAPER)
    request = route.calls.last.request
    assert "abdullah" not in str(request.url).lower()
    assert "abdullah" not in str(request.headers).lower()
