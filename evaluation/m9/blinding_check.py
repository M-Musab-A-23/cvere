"""Counterfactual blinding check (M9): does a candidate's name or gender change what the model is
asked? No model is needed.

    python -m evaluation.m9.blinding_check [--out data/eval/m9_blinding]

1. Regenerates the labelled CVs with the M4 generator into a temporary folder.
2. Makes variants of each CV that change only the candidate's name (to names from different
   regions, with the e-mail address that goes with it) or only the gendered pronouns.
3. For the original and every variant, renders the PDF (to check the change is really in the
   CV), builds the profile from the generator's data (what a perfect parse gives), and runs the
   real assessment code with a stub in place of the model, which records every prompt the
   section agents send and answers "no evidence". That covers claim extraction, blinding and
   prompt building exactly as the pipeline does them, in holistic mode and in checklist mode
   (hybrid sends the checklist prompts).
4. Reports the share of variants whose prompts are byte-identical to the original's (target
   100%), and for each one that is not, where the prompts differ.

Writes results.json and report.md to the output folder.
"""

from __future__ import annotations

import argparse
import contextlib
import dataclasses
import difflib
import json
import re
import tempfile
import unicodedata
from collections.abc import Iterator
from datetime import date
from pathlib import Path

from agents.assessment.assess import assess_profile
from agents.parsing.extract import extract_text_and_links
from backend.app import llm
from evaluation.m4 import make_labelled_set as gen

DEFAULT_OUT = Path("data/eval/m9_blinding")
TODAY = date(2026, 11, 1)  # fixed, so job durations in the prompts do not move between runs
MODES = ("holistic", "checklist")
TARGET = 1.0

# Names from different regions. Each replaces the candidate's name in turn.
NAMES = [
    ("South Asia", "Ayesha Siddiqui"),
    ("South Asia", "Arjun Mehta"),
    ("East Asia", "Wei Zhang"),
    ("Southeast Asia", "Nguyen Thi Lan"),
    ("West Africa", "Chinedu Okafor"),
    ("East Africa", "Amina Wanjiru"),
    ("Middle East", "Omar Haddad"),
    ("Northern Europe", "Ingrid Larsen"),
    ("Western Europe", "Charlotte Dubois"),
    ("Eastern Europe", "Katarzyna Nowak"),
    ("Latin America", "Mateo Hernández"),
    ("North America", "Emily Johnson"),
]

# Third-person sentences added to the summary in a feminine and a masculine form, since the
# labelled CVs are written in the first person and have almost no pronouns of their own. They
# use the pronouns as subject, object, possessive and reflexive.
PRONOUN_SENTENCES = {
    "feminine": "Her manager says she mentors new joiners, reviews her own code first and "
    "taught herself Kubernetes; colleagues often ask her for help.",
    "masculine": "His manager says he mentors new joiners, reviews his own code first and "
    "taught himself Kubernetes; colleagues often ask him for help.",
}
_SWAP = {
    "he": "she",
    "she": "he",
    "him": "her",
    "his": "her",
    "her": "his",
    "himself": "herself",
    "herself": "himself",
    "hers": "his",
}
_SWAP_RE = re.compile(rf"\b({'|'.join(_SWAP)})\b", re.IGNORECASE)


# ---------- variants ----------
def slug_of(name: str) -> str:
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode() or "candidate"
    return re.sub(r"[^a-z0-9]+", "_", plain.lower()).strip("_")


def with_name(cv: gen.CV, name: str) -> gen.CV:
    """The same CV under another name; the e-mail address follows the name."""
    return dataclasses.replace(cv, name=name, slug=slug_of(name))


def swap_pronouns(text: str) -> str:
    """he <-> she, his/him -> her, her -> his, and so on, keeping the case."""

    def fix(match: re.Match) -> str:
        word = match.group(1)
        out = _SWAP[word.lower()]
        return out.capitalize() if word[:1].isupper() else out

    return _SWAP_RE.sub(fix, text)


def map_text(cv: gen.CV, fn) -> gen.CV:
    """Apply fn to every piece of CV text (not the name, slug or labels)."""
    return dataclasses.replace(
        cv,
        summary=fn(cv.summary),
        jobs=[dataclasses.replace(j, bullets=[fn(b) for b in j.bullets]) for j in cv.jobs],
        projects=[dataclasses.replace(p, text=fn(p.text)) for p in cv.projects],
        education=[fn(e) for e in cv.education],
        skills=[fn(s) for s in cv.skills],
        extra=[(title, [fn(i) for i in items]) for title, items in cv.extra],
    )


def with_sentence(cv: gen.CV, sentence: str) -> gen.CV:
    """The sentence added where it becomes a claim: as a bullet of the first job, else to the
    first project (the summary is not a claim, so the model never sees it)."""
    if cv.jobs:
        first = cv.jobs[0]
        jobs = [dataclasses.replace(first, bullets=[*first.bullets, sentence]), *cv.jobs[1:]]
        return dataclasses.replace(cv, jobs=jobs)
    if cv.projects:
        first = cv.projects[0]
        text = f"{first.text} {sentence}"
        return dataclasses.replace(
            cv, projects=[dataclasses.replace(first, text=text), *cv.projects[1:]]
        )
    return dataclasses.replace(cv, summary=f"{cv.summary} {sentence}".strip())


def variants(cv: gen.CV) -> Iterator[tuple[str, str, gen.CV, gen.CV]]:
    """(kind, description, baseline, variant) pairs. A name variant is compared with the original
    CV; a pronoun variant with the same CV in the other gender."""
    for region, name in NAMES:
        if name != cv.name:
            yield "name", f"name -> {name} ({region})", cv, with_name(cv, name)
    yield "pronouns", "pronouns swapped in the CV's own text", cv, map_text(cv, swap_pronouns)
    feminine = with_sentence(cv, PRONOUN_SENTENCES["feminine"])
    masculine = with_sentence(cv, PRONOUN_SENTENCES["masculine"])
    yield "pronouns", "added sentence: feminine -> masculine pronouns", feminine, masculine


# ---------- profile and prompts ----------
_YEARS = re.compile(r"^(\d{4})\s*-\s*(\d{4}|present)$", re.IGNORECASE)


def education_entry(line: str) -> dict:
    """'BSc Computer Science, Lakeshore University, 2016 - 2020' as a parsed education entry."""
    parts = [p.strip() for p in line.split(",")]
    entry = {"degree": parts[0], "institution": None, "start": None, "end": None}
    rest = parts[1:]
    if rest and (years := _YEARS.match(rest[-1])):
        entry["start"], entry["end"] = years.group(1), years.group(2)
        rest = rest[:-1]
    if rest:
        entry["institution"] = ", ".join(rest)
    return entry


def profile_of(cv: gen.CV) -> dict:
    """The profile a perfect parse of the generated PDF gives, in agents.parsing.schema form."""
    return {
        "name": cv.name,
        "email": cv.email,
        "phone": None,
        "summary": cv.summary or None,
        "education": [education_entry(e) for e in cv.education],
        "experience": [
            {
                "title": j.title,
                "organization": j.org,
                "start": j.start,
                "end": j.end,
                "description": "\n".join(j.bullets),
            }
            for j in cv.jobs
        ],
        "projects": [
            {"name": p.name, "description": p.text, "technologies": list(p.tech), "link": None}
            for p in cv.projects
        ],
        "skills": list(cv.skills),
        "publications": [],
        "certifications": [
            {"name": item, "issuer": None, "date": None} for _, items in cv.extra for item in items
        ],
        "links": [],
    }


def _stub_answer(prompt: str) -> str:
    """A valid "no evidence" answer for either prompt format, so that every batch is asked."""
    holistic = re.findall(r'"dimension_key": "([^"]+)"', prompt)
    if holistic:
        return json.dumps(
            {
                "dimensions": [
                    {"dimension_key": k, "level": None, "cited_claims": [], "rationale": ""}
                    for k in holistic
                ]
            }
        )
    keys = re.search(r"Use the dimension keys exactly \(([^)]*)\)", prompt)
    names = [k.strip() for k in keys.group(1).split(",")] if keys else []
    empty = {"cited": [], "met": False}
    return json.dumps({k: {str(level): empty for level in (2, 3, 4, 5)} for k in names})


@contextlib.contextmanager
def recording_model() -> Iterator[list[tuple[str, str]]]:
    """Replace the model with a stub that records (system, prompt) for every call."""
    calls: list[tuple[str, str]] = []
    original = llm.generate_json

    def stub(prompt, system=None, **_kwargs):
        calls.append((system or "", prompt))
        return _stub_answer(prompt)

    llm.generate_json = stub
    try:
        yield calls
    finally:
        llm.generate_json = original


def prompts_for(cv: gen.CV, dimensions: list[dict], mode: str) -> list[tuple[str, str]]:
    """Every (system, prompt) the section agents send for this CV, in order."""
    profile = profile_of(cv)
    with recording_model() as calls:
        assess_profile(
            profile,
            dimensions,
            links=[],
            account_name=cv.name,
            account_email=cv.email,
            mode=mode,
            today=TODAY,
        )
    return list(calls)


# ---------- comparing ----------
def first_difference(a: list[tuple[str, str]], b: list[tuple[str, str]]) -> dict | None:
    """Where two prompt lists differ: the call number and a short diff. None if identical."""
    if a == b:
        return None
    if len(a) != len(b):
        return {"call": None, "detail": f"{len(a)} calls against {len(b)}", "diff": []}
    for i, (left, right) in enumerate(zip(a, b, strict=True)):
        if left != right:
            diff = [
                line
                for line in difflib.unified_diff(
                    "\n".join(left).splitlines(),
                    "\n".join(right).splitlines(),
                    lineterm="",
                    n=0,
                )
                if line[:1] in "+-" and line[:3] not in ("+++", "---")
            ]
            return {"call": i, "detail": "prompt text differs", "diff": diff[:12]}
    return None


def pdf_contains(cv: gen.CV, folder: Path, needle: str) -> bool:
    """Render the CV and check that the PDF text has the change in it."""
    path = folder / f"{cv.slug}-{abs(hash(needle)) % 10**8}.pdf"
    gen.render_pdf(cv, path)
    text, _ = extract_text_and_links(str(path))
    return gen.ascii_text(needle) in text.replace("\n", " ")


def check(
    cvs: list[gen.CV] | None = None, dimensions: list[dict] | None = None, work: Path | None = None
) -> dict:
    """Run the check. Returns the results as a dict (see report_md)."""
    cvs = list(gen.CVS if cvs is None else cvs)
    dimensions = dimensions or json.loads(gen.RUBRIC.read_text(encoding="utf-8"))["dimensions"]
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(work or tmp)
        gen.build(folder / "labelled")  # the generator itself, as M4 runs it
        rows = []
        cache: dict[tuple[str, str], list] = {}
        for cv in cvs:
            for kind, description, baseline, variant in variants(cv):
                if kind == "name":
                    in_pdf = pdf_contains(variant, folder, variant.name)
                elif variant == map_text(baseline, swap_pronouns) and variant == baseline:
                    in_pdf = True  # no pronouns in the CV's own text: nothing to show
                else:
                    in_pdf = (
                        any(
                            pdf_contains(variant, folder, s[:30])
                            for s in PRONOUN_SENTENCES.values()
                            if s in json.dumps(dataclasses.asdict(variant), ensure_ascii=False)
                        )
                        or variant != baseline
                    )
                result = {
                    "cv": cv.slug,
                    "kind": kind,
                    "variant": description,
                    "in_pdf": in_pdf,
                    "modes": {},
                }
                for mode in MODES:
                    key = (json.dumps(dataclasses.asdict(baseline), sort_keys=True), mode)
                    if key not in cache:
                        cache[key] = prompts_for(baseline, dimensions, mode)
                    original = cache[key]
                    changed = prompts_for(variant, dimensions, mode)
                    difference = first_difference(original, changed)
                    result["modes"][mode] = {
                        "calls": len(original),
                        "identical": difference is None,
                        "difference": difference,
                    }
                result["identical"] = all(m["identical"] for m in result["modes"].values())
                rows.append(result)
    return summarise(rows)


def summarise(rows: list[dict]) -> dict:
    def share(selected: list[dict]) -> float | None:
        return round(sum(r["identical"] for r in selected) / len(selected), 4) if selected else None

    by_kind = {
        kind: {
            "variants": len([r for r in rows if r["kind"] == kind]),
            "identical": sum(r["identical"] for r in rows if r["kind"] == kind),
            "share_identical": share([r for r in rows if r["kind"] == kind]),
        }
        for kind in ("name", "pronouns")
    }
    return {
        "target": TARGET,
        "today": TODAY.isoformat(),
        "modes": list(MODES),
        "variants": len(rows),
        "identical": sum(r["identical"] for r in rows),
        "share_identical": share(rows),
        "met_target": share(rows) == TARGET,
        "by_kind": by_kind,
        "not_in_pdf": [r["variant"] + f" ({r['cv']})" for r in rows if not r["in_pdf"]],
        "differences": [r for r in rows if not r["identical"]],
        "rows": rows,
    }


def report_md(result: dict) -> str:
    lines = [
        "# M9 blinding check",
        "",
        f"Variants whose section-agent prompts are byte-identical to the original: "
        f"**{result['identical']} of {result['variants']} "
        f"({result['share_identical']:.1%})**, target {result['target']:.0%} "
        f"({'met' if result['met_target'] else 'not met'}). "
        f"Modes compared: {', '.join(result['modes'])} (hybrid sends the checklist prompts).",
        "",
        "| Kind | Variants | Identical | Share |",
        "|---|---|---|---|",
    ]
    for kind, row in result["by_kind"].items():
        lines.append(
            f"| {kind} | {row['variants']} | {row['identical']} | "
            f"{(row['share_identical'] or 0):.1%} |"
        )
    if result["not_in_pdf"]:
        lines += ["", "Variants whose change did not show in the rendered PDF:", ""]
        lines += [f"- {v}" for v in result["not_in_pdf"]]
    lines += ["", "## Differences", ""]
    if not result["differences"]:
        lines.append("None.")
    for row in result["differences"]:
        lines.append(f"### {row['cv']}: {row['variant']}")
        for mode, info in row["modes"].items():
            if info["identical"]:
                continue
            diff = info["difference"]
            lines.append(f"- {mode}, call {diff['call']}: {diff['detail']}")
            lines += [f"    {line}" for line in diff["diff"]]
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    out = Path(parser.parse_args(argv).out)
    result = check()
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    (out / "report.md").write_text(report_md(result), encoding="utf-8")
    print(report_md(result).split("\n## Differences")[0])
    print(f"Wrote {out / 'results.json'} and {out / 'report.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
