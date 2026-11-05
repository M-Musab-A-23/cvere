"""Blinding: remove identity from everything that goes to the model. Deterministic.

Removed: name (replaced by "the candidate"), email, phone, address, date of birth, photo
references, gender words and pronouns, nationality, marital status and religion. Institution names
are kept because education needs them; the prompts tell the model not to judge by prestige.

Organisation names (employer, institution, certification issuer) are blinded more lightly than
free text: only the candidate's full name or first name goes from them, never a standalone
surname, so that "Costa e Filhos" reads the same whoever the candidate is. A family business
name can therefore still hint at a surname (see docs/fairness.md).
"""

import re
from dataclasses import dataclass, field, replace

from .claims import DESCRIPTION_MARKER, Claim, shorten

REPLACEMENT = "the candidate"
MIN_NAME_TOKEN = 3

_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE = re.compile(r"(?<![\w])\+?\(?\d[\d\s().-]{7,}\d(?![\w])")
_YEAR_ONLY = re.compile(r"^(19|20)\d{2}$")
_URL = re.compile(r"(?:https?://)?(?:[\w-]+\.)+[a-z]{2,}(?:/[^\s,;)]*)?", re.IGNORECASE)

# "Label: value" fields that carry personal data; the whole value up to the end of the line goes.
_FIELD_LABELS = (
    r"address|residence|home address|date of birth|d\.?o\.?b\.?|birth ?date|birthday|born|"
    r"place of birth|age|gender|sex|nationality|citizenship|marital status|religion|"
    r"father'?s name|cnic|passport(?: no\.?| number)?|national id"
)
_LABELLED = re.compile(
    rf"\b(?:{_FIELD_LABELS})\b\s*[:\-]\s*[^\n|;]*?(?=\.\s|\.$|[\n|;]|$)", re.IGNORECASE
)
_BORN = re.compile(r"\b(?:born|dob)\s+(?:on|in)?\s*[\w ,/.-]{4,30}", re.IGNORECASE)
_PHOTO = re.compile(
    r"\b(?:passport[- ]size\s+)?(?:photo(?:graph)?s?|picture|headshot|photo\s*id)\b"
    r"(?:\s+(?:attached|enclosed|below|above))?",
    re.IGNORECASE,
)
_MARITAL = re.compile(
    r"\b(?:married|unmarried|divorced|widowed|widow|widower|engaged)\b|"
    r"\b(?:is|am|are)\s+single\b(?![-\w])",
    re.IGNORECASE,
)
_TITLES = re.compile(r"\b(?:Mr|Mrs|Ms|Miss|Mister)\b\.?(?=\s+[A-Z])")
_NATIONAL = re.compile(
    r"\b(?:citizen of|national of|nationality)\s+[A-Z][\w-]+|"
    r"\b[A-Z][a-z]+\s+(?:national|citizen)\b"
)
_RELIGION = re.compile(
    r"\b(?:muslim|christian|hindu|sikh|buddhist|jewish|islam|catholic|protestant)\b", re.IGNORECASE
)
_GENDER_WORDS = re.compile(
    r"\b(?:female|male|gentleman|gentlemen|lady|ladies|woman|women|man|men|boy|girl|"
    r"husband|wife)\b(?![-\w])",
    re.IGNORECASE,
)
# Pronouns become gender-neutral ones. "her" is read as possessive.
_PRONOUNS = {
    "he": "they",
    "she": "they",
    "him": "them",
    "her": "their",
    "his": "their",
    "hers": "theirs",
    "himself": "themselves",
    "herself": "themselves",
}
_PRONOUN_RE = re.compile(rf"\b({'|'.join(_PRONOUNS)})\b", re.IGNORECASE)
# "her" is an object, not a possessive, when a function word, punctuation or the end follows it
# ("ask her for help", "thanked her."): it becomes "them", as "him" does, so the blinded text
# does not show which pronoun was there.
_HER_OBJECT = re.compile(
    r"\b(her)\b(?=\s*(?:[.,;:!?)\]]|$)|\s+(?:for|to|as|and|or|but|nor|in|on|at|with|from|by|"
    r"about|into|onto|over|under|after|before|during|through|that|if|when|while|because|so|"
    r"the|a|an|this|these|those|how|what|why|up|out|off|back|again|too|also|well|once|"
    r"twice|first|last|every|each|some|all|both)\b)",
    re.IGNORECASE,
)

# Words in a model rationale that must not drive a score.
_PROTECTED_RATIONALE = re.compile(
    r"\b(?:gender|female|male|woman|women|man|men|his|her|hers|him|he|she|"
    r"age|aged|young|elderly|married|marital|nationality|"
    r"citizen(?:ship)?|ethnic\w*|race|racial|religio\w*|muslim|christian|hindu|"
    r"disabilit\w*|pregnan\w*)\b",
    re.IGNORECASE,
)
_PRESTIGE = re.compile(
    r"\b(?:prestig\w*|elite|top[- ]tier|top[- ]ranked|highly[- ]ranked|world[- ]class|"
    r"renowned|reputed|reputable|well[- ]known|famous|ivy|leading (?:university|institution)|"
    r"best (?:university|institution)|ranked)\b",
    re.IGNORECASE,
)


@dataclass
class Identity:
    """What to remove: names, emails and phones as the candidate gave them."""

    names: list[str] = field(default_factory=list)
    emails: list[str] = field(default_factory=list)
    phones: list[str] = field(default_factory=list)
    protect: list[str] = field(default_factory=list)  # organisation names, blinded lightly

    @classmethod
    def from_profile(
        cls,
        profile: dict,
        account_name: str | None = None,
        account_email: str | None = None,
        phone: str | None = None,
    ) -> "Identity":
        names = [n for n in (profile.get("name"), account_name) if n and n.strip()]
        emails = [e for e in (profile.get("email"), account_email) if e]
        phones = [p for p in (profile.get("phone"), phone) if p]
        protect = [
            value.strip()
            for section, key in (
                ("education", "institution"),
                ("experience", "organization"),
                ("certifications", "issuer"),
            )
            for item in profile.get(section) or []
            if isinstance((value := item.get(key)), str) and value.strip()
        ]
        return cls(names, emails, phones, protect)

    def organisation_tokens(self) -> list[str]:
        """What is removed inside an organisation name: each full name and each first name."""
        tokens = []
        for name in self.names:
            name = name.strip()
            tokens.append(name)
            parts = [t for t in re.split(r"[\s,]+", name) if t]
            if len(parts) > 1 and len(parts[0]) >= MIN_NAME_TOKEN:
                tokens.append(parts[0])
        return sorted(dict.fromkeys(tokens), key=len, reverse=True)

    def name_tokens(self) -> list[str]:
        tokens = []
        for name in self.names:
            tokens.append(name.strip())
            tokens.extend(t for t in re.split(r"[\s,]+", name) if len(t) >= MIN_NAME_TOKEN)
        # longest first so the full name goes before its parts
        return sorted(dict.fromkeys(tokens), key=len, reverse=True)


def _is_year_run(value: str) -> bool:
    parts = re.split(r"[\s().-]+", value.strip("+() "))
    return all(_YEAR_ONLY.match(p) for p in parts if p)


def _replace_phone(match: re.Match) -> str:
    value = match.group(0)
    digits = re.sub(r"\D", "", value)
    if not 9 <= len(digits) <= 15 or _is_year_run(value):
        return value
    return ""


def _scrub_urls(text: str, tokens: list[str]) -> str:
    """Name parts inside links (github.com/janedoe) become 'user'."""

    def fix(match: re.Match) -> str:
        url = match.group(0)
        for token in tokens:
            url = re.sub(re.escape(token.replace(" ", "")), "user", url, flags=re.IGNORECASE)
            url = re.sub(re.escape(token), "user", url, flags=re.IGNORECASE)
        return url

    return _URL.sub(fix, text)


def _blind_organisation(name: str, identity: Identity) -> str:
    """An organisation name without the candidate's full name or first name, but with any
    standalone surname left in."""
    for token in identity.organisation_tokens():
        name = re.sub(rf"(?<![\w]){re.escape(token)}(?![\w])", REPLACEMENT, name, flags=re.I)
    return name


def blind_text(text: str, identity: Identity) -> str:
    """Return text with identifying and protected information removed."""
    if not text:
        return text
    kept: dict[str, str] = {}
    for i, organisation in enumerate(sorted(set(identity.protect), key=len, reverse=True)):
        marker = f"\x00{i}\x00"
        if organisation in text:
            kept[marker] = _blind_organisation(organisation, identity)
            text = text.replace(organisation, marker)

    text = _EMAIL.sub("", text)
    for email in identity.emails:
        text = re.sub(re.escape(email), "", text, flags=re.IGNORECASE)
    for phone in identity.phones:
        digits = re.sub(r"\D", "", phone)
        if len(digits) >= 7:
            pattern = r"\D*".join(digits)
            text = re.sub(rf"\+?{pattern}", "", text)
    text = _LABELLED.sub("", text)
    text = _PHONE.sub(_replace_phone, text)

    tokens = identity.name_tokens()
    text = _scrub_urls(text, tokens)
    for token in tokens:
        text = re.sub(
            rf"(?<![\w]){re.escape(token)}(?![\w])", REPLACEMENT, text, flags=re.IGNORECASE
        )

    text = _BORN.sub("", text)
    text = _PHOTO.sub("", text)
    text = _NATIONAL.sub("", text)
    text = _MARITAL.sub("", text)
    text = _RELIGION.sub("", text)
    text = _TITLES.sub("", text)
    text = _TITLES.sub("", text)
    text = _GENDER_WORDS.sub("", text)
    text = _HER_OBJECT.sub(lambda m: _match_case("them", m.group(1)), text)
    text = _PRONOUN_RE.sub(lambda m: _match_case(_PRONOUNS[m.group(1).lower()], m.group(1)), text)

    for marker, institution in kept.items():
        text = text.replace(marker, institution)
    text = re.sub(rf"(?:{REPLACEMENT}[ ,]*){{2,}}", f"{REPLACEMENT} ", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r"\s+([.,;:])", r"\1", text)
    text = re.sub(r"[,;]\s*(?=[.,;])", "", text)
    text = re.sub(r"\.{2,}", ".", text)
    text = re.sub(r"([(\[])\s*[,;|]*\s*([)\]])", "", text)
    return text.strip(" ,;|-\n")


def _match_case(replacement: str, original: str) -> str:
    return replacement.capitalize() if original[:1].isupper() else replacement


def blind_claims(claims: list[Claim], identity: Identity) -> list[Claim]:
    """Copies of the claims with blinded text. Ids and verdict-relevant meta are unchanged."""
    return [replace(claim, text=_blind_claim_text(claim, identity)) for claim in claims]


def _blind_claim_text(claim: Claim, identity: Identity) -> str:
    """Blind the claim first and cut the description to its length limit afterwards, so that a
    word the blinder changes cannot move where the cut falls."""
    lead, marker, _ = claim.text.partition(DESCRIPTION_MARKER)
    full = claim.meta.get("description")
    if marker and isinstance(full, str) and full:
        text = blind_text(lead + marker + re.sub(r"\s+", " ", full).strip(), identity)
        head, marker, tail = text.partition(DESCRIPTION_MARKER)
        return head + marker + shorten(tail) if marker else text
    return blind_text(claim.text, identity)


def protected_mentions(text: str) -> list[str]:
    """Protected attributes named in a model rationale."""
    return sorted({m.group(0).lower() for m in _PROTECTED_RATIONALE.finditer(text or "")})


def prestige_mentions(text: str) -> list[str]:
    """Institution-prestige wording in a model rationale."""
    return sorted({m.group(0).lower() for m in _PRESTIGE.finditer(text or "")})
