"""Turn fetched HTML into plain text, and match names and titles loosely. No network."""

import re
import unicodedata
from html.parser import HTMLParser

_SKIP = {"script", "style", "noscript", "svg", "template"}
_WORD = re.compile(r"[a-z0-9]+")
FIRST_CHARS = 5 * 1024  # how much page text is searched for a project name


class _Text(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.parts: list[str] = []
        self._skip = 0
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        if tag in _SKIP:
            self._skip += 1
        elif tag == "title":
            self._in_title = True

    def handle_endtag(self, tag):
        if tag in _SKIP and self._skip:
            self._skip -= 1
        elif tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self._skip:
            self.parts.append(data)


def html_text(html: str) -> tuple[str, str]:
    """(title, visible text) of an HTML page, whitespace collapsed."""
    parser = _Text()
    try:
        parser.feed(html)
        parser.close()
    except Exception:  # broken markup: use what was read
        pass
    return " ".join(parser.title.split()), " ".join(" ".join(parser.parts).split())


def ascii_fold(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()


def words(text: str) -> list[str]:
    """Lower-case alphanumeric words, accents removed, punctuation ignored."""
    return _WORD.findall(ascii_fold(text).lower())


def mentions(name: str, haystack: str) -> bool:
    """Does the haystack contain the name as whole words, ignoring case and punctuation?"""
    wanted = words(name)
    if not wanted:
        return False
    return f" {' '.join(wanted)} " in f" {' '.join(words(haystack))} "


def excerpt(text: str, needle: str, before: int = 60, after: int = 120) -> str:
    """A short piece of the text around the first case-insensitive occurrence of the needle."""
    at = text.lower().find(needle.lower())
    if at < 0:
        return text[: before + after]
    return text[max(0, at - before) : at + len(needle) + after]


# ---------- people ----------
_TITLES = {"mr", "mrs", "ms", "miss", "dr", "prof", "sir", "engr"}


def name_words(name: str) -> list[str]:
    return [w for w in words(name) if w not in _TITLES]


def name_matches(candidate: str, text: str) -> bool:
    """Is the candidate named in the text? Handles reordering ("Khan, Ayesha") and initials
    ("A. Khan"). At least two name words must agree, or one word plus initials for the rest, and
    they must sit close together; a lone first name never counts for a longer name."""
    parts = name_words(candidate)
    full = [w for w in parts if len(w) > 1]
    initials = [w for w in parts if len(w) == 1]
    if not full:
        return False
    page = words(text)
    for at, word in enumerate(page):
        if word not in full:
            continue
        window = page[max(0, at - 6) : at + 7]
        seen = set(window)
        exact = {w for w in full if w in seen}
        single = {w for w in seen if len(w) == 1}
        longer = [w for w in window if len(w) > 1]
        by_initial = [w for w in full if w not in seen and w[0] in single]
        by_initial += [i for i in initials if any(w.startswith(i) for w in longer)]
        if len(parts) == 1:
            return True
        if len(exact) >= 2 or (exact and len(exact) + len(by_initial) >= len(parts)):
            return True
    return False


def shares_a_name_word(a: str, b: str) -> bool:
    """Do two names have any full word in common?"""
    return bool({w for w in name_words(a) if len(w) > 1} & {w for w in name_words(b) if len(w) > 1})
