"""Check a publication claim against Crossref (DOI) or arXiv (identifier)."""

import re
from urllib.parse import quote

# The reply comes from the network: defusedxml refuses entity expansion (billion laughs) and
# external entities, which the standard library parser would process.
from defusedxml import DefusedXmlException
from defusedxml.ElementTree import ParseError, fromstring

from agents.assessment.claims import Claim

from .base import VerificationResult, VerifyContext, evidence_item, unverifiable
from .http import FetchError
from .links import claim_url
from .pages import name_words, words

TITLE_MATCH = 0.7  # share of the claimed title's words found in the real title
TITLE_CLASH = 0.2  # below this the DOI belongs to a clearly different work
CROSSREF = "https://api.crossref.org/works/"
ARXIV = "https://export.arxiv.org/api/query"
_DOI = re.compile(r"10\.\d{4,9}/[^\s\"'<>]+", re.IGNORECASE)
_ARXIV_URL = re.compile(r"arxiv\.org/(?:abs|pdf)/(\d{4}\.\d{4,5})", re.IGNORECASE)
_ARXIV_TEXT = re.compile(r"arxiv[:\s]*(\d{4}\.\d{4,5})", re.IGNORECASE)
_ATOM = "{http://www.w3.org/2005/Atom}"


def find_doi(*texts: str) -> str | None:
    for text in texts:
        if match := _DOI.search(text or ""):
            return match.group(0).rstrip(".,;:)]}")
    return None


def find_arxiv_id(*texts: str) -> str | None:
    for text in texts:
        for pattern in (_ARXIV_URL, _ARXIV_TEXT):
            if match := pattern.search(text or ""):
                return match.group(1)
    return None


def title_overlap(claimed: str, found: str) -> float:
    """The share of the claimed title's words that the real title contains."""
    wanted = set(words(claimed)) - {"the", "a", "an", "of", "and", "in", "on", "for", "to", "with"}
    return len(wanted & set(words(found))) / len(wanted) if wanted else 0.0


def surname_among(candidate: str, authors: list[tuple[str, str]]) -> bool:
    """authors: (given names, family name). The last word of the candidate's name must be a family
    name, or two of their name words must appear in one author's name."""
    parts = [w for w in name_words(candidate) if len(w) > 1]
    if not parts:
        return False
    for given, family in authors:
        family_words, author_words = set(words(family)), set(words(f"{given} {family}"))
        if parts[-1] in family_words or len(set(parts) & author_words) >= 2:
            return True
    return False


class PublicationVerifier:
    """Supported when the title matches (70% word overlap) and the candidate's surname is among
    the authors; contradicted when a DOI resolves to a clearly different title (under 20%
    overlap); unverifiable otherwise, including when there is no DOI or arXiv identifier. Only
    api.crossref.org and export.arxiv.org are asked, with the identifier from the CV; the
    candidate's name is compared locally and never sent."""

    name = "publication"
    needs_network = True

    def applies_to(self, claim: Claim) -> bool:
        return claim.kind == "publication"

    def verify(self, claim: Claim, context: VerifyContext) -> VerificationResult:
        title = claim.meta.get("title", "")
        sources = (claim_url(claim) or "", title, claim.meta.get("venue", ""), claim.text)
        doi, arxiv = find_doi(*sources), find_arxiv_id(*sources)
        if not doi and not arxiv:
            return unverifiable(
                "No DOI or arXiv identifier is given, so the work cannot be looked up"
            )
        if not title:
            return unverifiable("The claim has no title to compare with the record")

        outcomes = []
        try:
            if doi:
                outcomes.append(self._crossref(doi, title, context))
            if arxiv and not (outcomes and outcomes[0].verdict == "supported"):
                outcomes.append(self._arxiv(arxiv, title, context))
        except FetchError as exc:
            return unverifiable(exc.reason)
        order = {"supported": 0, "contradicted": 1, "unverifiable": 2}
        return min(outcomes, key=lambda r: order.get(r.verdict, 3))

    def _compare(self, title, found_title, authors, url, source, context) -> VerificationResult:
        score = title_overlap(title, found_title)
        shown = evidence_item(
            url, f"{found_title} — {', '.join(f'{g} {f}'.strip() for g, f in authors[:4])}"
        )
        if score >= TITLE_MATCH:
            if surname_among(context.candidate_name, authors):
                return VerificationResult(
                    "supported",
                    0.9,
                    f"{source} has this work, and the candidate's surname is among its authors.",
                    [shown],
                )
            return VerificationResult(
                "unverifiable",
                0.4,
                f"{source} has a work with this title, but the candidate's surname is not among "
                "its authors",
                [shown],
            )
        if score < TITLE_CLASH:
            return VerificationResult(
                "contradicted",
                0.8,
                f"The identifier belongs to a different work in {source}: '{found_title[:120]}'.",
                [shown],
            )
        return unverifiable(
            f"The title in {source} is only partly similar to the claimed title",
            0.4,
            evidence=[shown],
        )

    def _crossref(self, doi: str, title: str, context: VerifyContext) -> VerificationResult:
        url = CROSSREF + quote(doi, safe="/()-._~:;=@")
        reply = context.fetch(url, None)
        if reply.status == 404:
            return unverifiable("The DOI was not found in Crossref")
        if reply.status != 200:
            return unverifiable(f"Crossref answered with status {reply.status}")
        try:
            work = reply.json()["message"]
            found = (work.get("title") or [""])[0]
            authors = [(a.get("given", ""), a.get("family", "")) for a in work.get("author", [])]
        except (ValueError, KeyError, TypeError, AttributeError):
            return unverifiable("Crossref sent an answer that could not be read")
        if not found:
            return unverifiable("Crossref has no title for this DOI")
        return self._compare(title, found, authors, f"https://doi.org/{doi}", "Crossref", context)

    def _arxiv(self, arxiv_id: str, title: str, context: VerifyContext) -> VerificationResult:
        reply = context.fetch(f"{ARXIV}?id_list={arxiv_id}", None)
        if reply.status != 200:
            return unverifiable(f"arXiv answered with status {reply.status}")
        try:
            entry = fromstring(reply.body).find(f"{_ATOM}entry")
            found = " ".join((entry.findtext(f"{_ATOM}title") or "").split())
            names = [a.findtext(f"{_ATOM}name") or "" for a in entry.findall(f"{_ATOM}author")]
        except (ParseError, DefusedXmlException, AttributeError):
            return unverifiable("arXiv has no record for this identifier")
        if not found or found.lower() == "error":
            return unverifiable("arXiv has no record for this identifier")
        authors = [(" ".join(n.split()[:-1]), n.split()[-1]) for n in names if n.split()]
        return self._compare(
            title, found, authors, f"https://arxiv.org/abs/{arxiv_id}", "arXiv", context
        )
