"""Deterministic link and identifier extraction."""

import pytest

from agents.parsing.links import (
    classify,
    dedupe_key,
    find_credential_ids,
    find_identifiers,
    find_links,
    merge_links,
    normalise_url,
)
from agents.parsing.schema import Link
from agents.parsing.text import Annotation


def urls(text, **kwargs):
    return [link.url for link in find_links(text, **kwargs)]


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("janedoe.com", "portfolio"),
        ("www.janedoe.com", "portfolio"),
        ("janedoe.github.io", "portfolio"),
        ("janedoe.github.io/about", "portfolio"),
        ("janedoe.netlify.app", "portfolio"),
        ("janedoe.vercel.app", "portfolio"),
        ("myname.dev/portfolio", "portfolio"),
        ("github.com/jane/repo", "code_repository"),
        ("linkedin.com/in/jane", "linkedin"),
        ("coursera.org/verify/XYZ", "certificate"),
        ("orcid.org/0000-0002-1825-0097", "publication"),
    ],
)
def test_bare_links_are_accepted_and_classified(text, kind):
    links = find_links(text)
    assert [link.kind for link in links] == [kind]


@pytest.mark.parametrize(
    "text",
    [
        "Node.js/Express",
        "React.js/Redux",
        "Vue.js/Nuxt",
        "Socket.io/Express",
        "ASP.NET/MVC",
        "Next.js/Prisma",
        "C#/.NET",
        "Built with socket.io, node.js and next.js",
    ],
)
def test_technology_names_are_not_links(text):
    assert find_links(text) == []


@pytest.mark.parametrize(
    "text",
    ["example.com", "https://example.com", "resume.pdf", "12.05.2023", "e.g. Python", "v1.2.3"],
)
def test_placeholders_and_filenames_are_not_links(text):
    assert find_links(text) == []


def test_labels_classify_and_are_kept():
    links = find_links("Portfolio: janedoe.photography")
    assert [(link.url, link.kind, link.label) for link in links] == [
        ("https://janedoe.photography", "portfolio", "Portfolio")
    ]
    publications = find_links("Publications: arxiv.org/abs/2101.00001")
    assert publications[0].kind == "publication"
    certificates = find_links("Certifications: credly.com/badges/abc")
    assert certificates[0].kind == "certificate"


def test_a_label_on_the_line_above_is_used():
    links = find_links("Portfolio\njanedoe.photography")
    assert links[0].kind == "portfolio"


def test_annotation_anchor_is_kept_and_used():
    links = find_links(
        "Jane Doe",
        annotations=[Annotation("https://janedoe.photography", "Portfolio", 2)],
    )
    assert links[0].kind == "portfolio"
    assert links[0].anchor == "Portfolio"
    assert links[0].page == 2


def test_doi_arxiv_and_orcid_identifiers_become_links():
    doi = find_links("DOI: 10.1109/ABC.123")
    assert doi[0].url == "https://doi.org/10.1109/ABC.123"
    assert doi[0].kind == "publication"
    assert doi[0].label == "DOI"

    arxiv = find_links("arXiv:2101.00001v2")
    assert arxiv[0].url == "https://arxiv.org/abs/2101.00001v2"

    orcid = find_links("ORCID 0000-0002-1825-0097")
    assert orcid[0].url == "https://orcid.org/0000-0002-1825-0097"


def test_identifier_values_are_exposed_for_the_profile():
    kinds = {
        identifier.kind: identifier.value
        for identifier in find_identifiers(
            "DOI 10.1109/abc and arXiv:2101.00001 and ORCID 0000-0002-1825-0097"
        )
    }
    assert kinds["doi"] == "10.1109/abc"
    assert kinds["arxiv"] == "2101.00001"
    assert kinds["orcid"] == "0000-0002-1825-0097"


def test_credential_ids_are_exposed():
    found = find_credential_ids("Coursera certificate\nCredential ID ABC123")
    assert [(item.value, item.context) for item in found] == [("ABC123", "Credential ID ABC123")]


def test_tracking_parameters_are_removed():
    links = find_links("https://www.linkedin.com/in/jane?utm_source=cv&utm_medium=pdf&fbclid=xyz")
    assert links[0].url == "https://www.linkedin.com/in/jane"
    assert normalise_url("https://example.org/a?b=1&utm_campaign=x") == (
        "https://example.org/a?b=1"
    )


def test_duplicates_across_scheme_www_and_trailing_slash_collapse():
    text = (
        "http://github.com/jane/repo "
        "https://www.github.com/jane/repo/ "
        "https://github.com/jane/repo?utm_source=cv"
    )
    assert urls(text) == ["http://github.com/jane/repo"]


def test_dedupe_key_ignores_scheme_www_and_trailing_slash():
    assert dedupe_key("https://www.GitHub.com/jane/repo/") == dedupe_key(
        "http://github.com/jane/repo"
    )


def test_international_domains_are_encoded():
    assert urls("m\u00fcnchen.de") == ["https://xn--mnchen-3ya.de"]


def test_form_links_win_and_cv_metadata_fills_the_gaps():
    form = [Link(url="https://github.com/jane", kind="code_repository", source="form")]
    cv = [
        Link(
            url="https://github.com/jane/",
            kind="other",
            source="cv",
            label="Code",
            page=2,
        )
    ]
    merged = merge_links(form, cv)
    assert len(merged) == 1
    assert merged[0].source == "form"
    assert merged[0].kind == "code_repository"
    assert merged[0].label == "Code"
    assert merged[0].page == 2


def test_classify_by_host():
    assert classify("https://github.com/jane") == "code_repository"
    assert classify("https://linkedin.com/in/jane") == "linkedin"
    assert classify("https://coursera.org/verify/X") == "certificate"
    assert classify("https://orcid.org/0000-0002-1825-0097") == "publication"
    assert classify("https://janedoe.com") == "portfolio"
    assert classify("https://unknown.test/path") == "other"


def test_normalise_rejects_non_http_and_credentials():
    assert normalise_url("mailto:jane@example.com") is None
    assert normalise_url("javascript:alert(1)") is None
    assert normalise_url("https://user:pass@example.org") is None
    assert normalise_url("not a url") is None
