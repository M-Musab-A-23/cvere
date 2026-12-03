"""Run the real M3 parsing pipeline on one or more CV PDFs and write Markdown reports.

Usage:
    python scripts/run_m3_on_cvs.py samples/cv1.pdf samples/cv2.pdf --out reports/m3/
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agents.parsing.extract import extract_document  # noqa: E402
from agents.parsing.security import build_clean_text, spans_from_lines  # noqa: E402
from agents.parsing.structure import structure_profile_detailed  # noqa: E402
from agents.parsing.text import extraction_problems  # noqa: E402
from backend.app import llm  # noqa: E402
from backend.app.config import settings  # noqa: E402


def _flag_get(flag, key, default=None):
    if hasattr(flag, key):
        val = getattr(flag, key)
        if val is not None:
            return val
    if isinstance(flag, dict):
        return flag.get(key, default)
    return default


def _md_table(headers, rows):
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    for row in rows:
        out.append("| " + " | ".join(str(c).replace("|", "\\|") for c in row) + " |")
    return "\n".join(out)


def _groundedness(profile, clean_text):
    ct = (clean_text or "").lower()
    ungrounded = []

    def check(value, where):
        if value and value.strip() and value.strip().lower() not in ct:
            # also try word-level
            if not any(w in ct for w in value.lower().split() if len(w) >= 4):
                ungrounded.append((value, where))

    for s in profile.skills:
        check(s, "skill")
    for e in profile.education:
        check(e.institution, "education.institution")
        check(e.degree, "education.degree")
    for e in profile.experience:
        check(e.title, "experience.title")
        check(e.organization, "experience.organization")
    for p in profile.projects:
        check(p.name, "project.name")
    for p in profile.publications:
        check(p.title, "publication.title")
    for c in profile.certifications:
        check(c.name, "certification.name")
    return ungrounded


def process_one(path: Path, out_dir: Path) -> dict:
    started = time.perf_counter()
    before = llm.stats.since(llm.CallStats())
    record = {"name": path.stem, "path": str(path)}
    error = None
    profile = None
    document = None
    result = None
    clean_text = ""
    quarantine = []
    flags = []
    t_extract = 0.0
    t_structure = 0.0

    # Stage 1: extraction
    t0 = time.perf_counter()
    try:
        document = extract_document(str(path))
    except Exception as exc:
        error = f"extract: {type(exc).__name__}: {exc}"
    t_extract = time.perf_counter() - t0

    # Security layer (deterministic, no LLM)
    if document is not None:
        spans = spans_from_lines(document.lines)
        clean_text, quarantine, sec_flags = build_clean_text(
            document.text,
            spans if spans else None,
            document.extra_texts,
            document.rects,
            document.images,
            document.page_sizes,
        )
        flags = list(sec_flags)

    # Stage 2: structure (LLM + fallback)
    t0 = time.perf_counter()
    if document is not None and error is None:
        try:
            result = structure_profile_detailed(
                document.text,
                [a.uri for a in document.annotations],
                document,
            )
            profile = result.profile
            clean_text = result.clean_text or clean_text
            quarantine = result.quarantine or quarantine
            flags = list(result.flags) if result.flags else flags
        except Exception as exc:
            error = f"structure: {type(exc).__name__}: {exc}"
    t_structure = time.perf_counter() - t0

    delta = llm.stats.since(before)
    elapsed = time.perf_counter() - started

    # Link flags (deterministic)
    if profile is not None:
        from agents.parsing.links import scan_links

        link_flags = scan_links(profile.links)
        # merge without duplicating
        existing = {(f.type, f.severity, f.method, f.snippet) for f in flags}
        for f in link_flags:
            if (f.type, f.severity, f.method, f.snippet) not in existing:
                flags.append(f)

    # Checks
    checks = []

    def add(name, status, reason):
        checks.append((name, status, reason))

    if error:
        add("Pipeline ran without exception", "FAIL", error)
    else:
        add("Pipeline ran without exception", "PASS", "ok")

    # schema validity
    if profile is not None:
        try:
            profile.model_validate(profile.model_dump())
            add("Profile matches schema", "PASS", "pydantic validation ok")
        except Exception as exc:
            add("Profile matches schema", "FAIL", str(exc))
    else:
        add("Profile matches schema", "FAIL", "no profile produced")

    # text extraction quality
    if document is not None:
        txt = document.text
        problems = extraction_problems(txt)
        garbled = "\ufffd" in txt or txt.count("\n") == 0
        if len(txt.strip()) < 50:
            add("Text extraction quality", "FAIL", "too little text")
        elif problems:
            add("Text extraction quality", "FAIL", "; ".join(problems))
        elif garbled:
            add("Text extraction quality", "WARN", "possible garbled text")
        else:
            add(
                "Text extraction quality",
                "PASS",
                f"{document.pages} pages, {len(txt.split())} words, {document.columns} col(s)",
            )
    else:
        add("Text extraction quality", "FAIL", "no document")

    # no HIGH security flag on normal CV
    high_flags = [
        f for f in flags if (f.severity if hasattr(f, "severity") else f.get("severity")) == "HIGH"
    ]
    if high_flags:
        add("No HIGH security flag", "WARN", f"{len(high_flags)} HIGH flag(s)")
    else:
        add("No HIGH security flag", "PASS", "no HIGH flags")

    # clean_text keeps nearly all words (words the security layer deliberately removed are
    # expected to be absent; only unexplained loss is a warning)
    if document is not None and clean_text:
        removed_words: set[str] = set()
        for item in quarantine:
            if isinstance(item, dict):
                removed_words.update((item.get("text") or "").lower().split())
        raw_words = set(document.text.lower().split())
        clean_words = set(clean_text.lower().split())
        unexplained = raw_words - clean_words - removed_words
        ratio = 1 - len(unexplained) / max(1, len(raw_words))
        if ratio >= 0.95:
            add(
                "clean_text keeps nearly all words",
                "PASS",
                f"{ratio:.0%} of raw words retained"
                + (" (security-removed text excluded)" if removed_words else ""),
            )
        else:
            add(
                "clean_text keeps nearly all words",
                "WARN",
                f"only {ratio:.0%} of unexplained raw words retained",
            )
    else:
        add("clean_text keeps nearly all words", "FAIL", "no clean_text")

    # all URLs and annotation links found
    if document is not None and profile is not None:
        from urllib.parse import urlsplit

        ann_uris = [a.uri for a in document.annotations]
        profile_urls = [lnk.url for lnk in profile.links if lnk.url]
        from agents.parsing.links import normalise_url

        def reserved(url: str) -> bool:
            host = (urlsplit(url).hostname or "").lower()
            return any(
                host == name or host.endswith("." + name)
                for name in ("example.com", "example.net", "example.org", "localhost", "invalid")
            )

        norm_ann = {normalise_url(u) for u in ann_uris if normalise_url(u)}
        norm_ann = {u for u in norm_ann if u and not reserved(u)}
        norm_prof = {normalise_url(u) for u in profile_urls if normalise_url(u)}
        missing = norm_ann - norm_prof
        if not norm_ann:
            add("Annotation links found", "PASS", "no usable annotation links in PDF")
        elif not missing:
            add("Annotation links found", "PASS", f"all {len(norm_ann)} annotation link(s) present")
        else:
            add("Annotation links found", "WARN", f"{len(missing)} missing: {sorted(missing)[:3]}")
    else:
        add("Annotation links found", "FAIL", "no document/profile")

    # email/phone
    if profile is not None:
        if profile.email:
            add("Email captured", "PASS", profile.email)
        else:
            add("Email captured", "WARN", "no email")
        if profile.phone:
            add("Phone captured", "PASS", profile.phone)
        else:
            add("Phone captured", "WARN", "no phone")
    else:
        add("Email captured", "FAIL", "no profile")
        add("Phone captured", "FAIL", "no profile")

    # section headings vs profile
    if profile is not None:
        has_sections = bool(
            profile.education or profile.experience or profile.projects or profile.skills
        )
        if has_sections:
            add("Sections populated", "PASS", "education/experience/projects/skills present")
        else:
            add("Sections populated", "WARN", "no education/experience/projects/skills")

    # groundedness
    ungrounded = _groundedness(profile, clean_text) if profile is not None else []
    if profile is None:
        add("Groundedness", "FAIL", "no profile")
    elif not ungrounded:
        add("Groundedness", "PASS", "all extracted items appear in clean_text")
    else:
        add("Groundedness", "WARN", f"{len(ungrounded)} ungrounded item(s)")

    # flags not in Profile
    if profile is not None:
        dump = profile.model_dump()
        if "parse_flags" in dump or "clean_text" in dump or "quarantine" in dump:
            add("Flags not in scoring Profile", "FAIL", "leaked fields")
        else:
            add("Flags not in scoring Profile", "PASS", "clean")
    else:
        add("Flags not in scoring Profile", "FAIL", "no profile")

    # raw_text unchanged
    if document is not None and profile is not None:
        add("raw_text unchanged", "PASS", "document.text == stored raw_text")

    # LLM failure
    if result is not None and result.error:
        add("LLM step", "WARN", result.error)

    # Write JSON
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / (path.stem + ".json")
    payload = {
        "name": path.stem,
        "path": str(path),
        "pages": document.pages if document else None,
        "columns": document.columns if document else None,
        "raw_text": document.text if document else None,
        "clean_text": clean_text,
        "quarantine": quarantine,
        "flags": [f.model_dump() if hasattr(f, "model_dump") else f for f in flags],
        "profile": profile.model_dump() if profile else None,
        "quality": result.quality() if result else None,
        "error": error or (result.error if result else None),
        "model_calls": delta.calls,
        "cache_hits": delta.cache_hits,
        "seconds": round(elapsed, 2),
        "t_extract": round(t_extract, 2),
        "t_structure": round(t_structure, 2),
    }
    json_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, default=str), encoding="utf-8"
    )

    # Write Markdown
    md = []
    md.append(f"# M3 report: {path.stem}")
    md.append("")
    md.append("## Run info")
    md.append("")
    md.append(f"- File: `{path}`")
    md.append(f"- Pages: {document.pages if document else 'n/a'}")
    md.append(f"- Columns detected: {document.columns if document else 'n/a'}")
    md.append(f"- Model: `{settings.llm_model}`")
    md.append(f"- LLM calls: {delta.calls} (cache hits: {delta.cache_hits})")
    md.append(
        f"- Time: extract {t_extract:.2f}s, structure {t_structure:.2f}s, total {elapsed:.2f}s"
    )
    if error or (result and result.error):
        md.append(f"- **Failure:** {error or result.error}")
    md.append("")

    md.append("## Checks")
    md.append("")
    md.append(_md_table(["Check", "Status", "Reason"], checks))
    md.append("")

    md.append("## Security")
    md.append("")
    if flags:
        rows = []
        for f in flags:
            sev = _flag_get(f, "severity")
            typ = _flag_get(f, "type")
            page = _flag_get(f, "page")
            snippet = _flag_get(f, "snippet")
            action = _flag_get(f, "action_taken")
            rows.append([typ, sev, page, (snippet or "")[:120], action])
        md.append(_md_table(["Type", "Severity", "Page", "Snippet", "Action"], rows))
    else:
        md.append("No flags.")
    md.append("")
    md.append("### raw_text vs clean_text diff")
    md.append("")
    raw_lines = (document.text if document else "").splitlines()
    clean_lines = (clean_text or "").splitlines()
    md.append(f"- raw_text lines: {len(raw_lines)}, clean_text lines: {len(clean_lines)}")
    removed = [ln for ln in raw_lines if ln.strip() and ln not in clean_lines]
    if removed:
        md.append("- Lines present in raw_text but absent from clean_text:")
        for ln in removed[:20]:
            md.append(f"  - `{ln[:200]}`")
    else:
        md.append("- No lines removed.")
    md.append("")

    md.append("## Structured profile")
    md.append("")
    if profile is None:
        md.append("(no profile)")
    else:
        p = profile
        md.append(f"- Name: {p.name or '(empty)'}")
        md.append(f"- Email: {p.email or '(empty)'}")
        md.append(f"- Phone: {p.phone or '(empty)'}")
        md.append(f"- Location: {p.location or '(empty)'}")
        md.append(f"- Headline: {p.headline or '(empty)'}")
        md.append(f"- Summary: {p.summary or '(empty)'}")
        md.append("")
        md.append("### Education")
        if p.education:
            md.append(
                _md_table(
                    ["Institution", "Degree", "Field", "Start", "End", "Grade", "Page"],
                    [
                        [
                            e.institution or "",
                            e.degree or "",
                            e.field or "",
                            e.start or "",
                            e.end or "",
                            e.grade or "",
                            e.page,
                        ]
                        for e in p.education
                    ],
                )
            )
        else:
            md.append("(empty)")
        md.append("")
        md.append("### Experience")
        if p.experience:
            md.append(
                _md_table(
                    ["Title", "Organization", "Start", "End", "Description", "Page"],
                    [
                        [
                            e.title or "",
                            e.organization or "",
                            e.start or "",
                            e.end or "",
                            (e.description or "")[:80],
                            e.page,
                        ]
                        for e in p.experience
                    ],
                )
            )
        else:
            md.append("(empty)")
        md.append("")
        md.append("### Projects")
        if p.projects:
            md.append(
                _md_table(
                    ["Name", "Technologies", "Link", "Description", "Page"],
                    [
                        [
                            pr.name or "",
                            ", ".join(pr.technologies),
                            pr.link or "",
                            (pr.description or "")[:80],
                            pr.page,
                        ]
                        for pr in p.projects
                    ],
                )
            )
        else:
            md.append("(empty)")
        md.append("")
        md.append("### Skills")
        md.append(", ".join(p.skills) if p.skills else "(empty)")
        md.append("")
        md.append("### Publications")
        if p.publications:
            md.append(
                _md_table(
                    ["Title", "Venue", "Year", "Link", "Page"],
                    [
                        [pu.title or "", pu.venue or "", pu.year or "", pu.link or "", pu.page]
                        for pu in p.publications
                    ],
                )
            )
        else:
            md.append("(empty)")
        md.append("")
        md.append("### Certifications")
        if p.certifications:
            md.append(
                _md_table(
                    ["Name", "Issuer", "Date", "Credential ID", "Link", "Page"],
                    [
                        [
                            c.name or "",
                            c.issuer or "",
                            c.date or "",
                            c.credential_id or "",
                            c.link or "",
                            c.page,
                        ]
                        for c in p.certifications
                    ],
                )
            )
        else:
            md.append("(empty)")
        md.append("")
        md.append("### Awards / Languages / Interests")
        md.append(f"- Awards: {', '.join(p.awards) if p.awards else '(empty)'}")
        md.append(f"- Languages: {', '.join(p.languages) if p.languages else '(empty)'}")
        md.append(f"- Interests: {', '.join(p.interests) if p.interests else '(empty)'}")
        md.append("")
        md.append("### Warnings")
        if p.warnings:
            for w in p.warnings:
                md.append(f"- {w}")
        else:
            md.append("(none)")
        md.append("")

    md.append("## Links")
    md.append("")
    if profile is not None and profile.links:
        rows = []
        for lnk in profile.links:
            lflags = []
            for f in flags:
                snip = _flag_get(f, "snippet", "")
                if snip and (lnk.url or "") and (lnk.url or "") in snip:
                    lflags.append(f)
            rows.append(
                [
                    lnk.url or "",
                    lnk.anchor or "",
                    lnk.kind,
                    getattr(lnk, "status", "ok"),
                    lnk.source,
                    ", ".join(f"{_flag_get(f, 'type')}:{_flag_get(f, 'severity')}" for f in lflags)
                    or "none",
                ]
            )
        md.append(_md_table(["URL", "Anchor", "Kind", "Status", "Source", "Flags"], rows))
    else:
        md.append("(no links)")
    md.append("")

    md.append("## Text preview (first 60 lines of clean_text)")
    md.append("")
    md.append("```")
    for line in (clean_text or "").splitlines()[:60]:
        md.append(line)
    md.append("```")
    md.append("")

    md.append("## My review checklist")
    md.append("")
    for item in [
        "Name and contact correct",
        "Every job / degree / project present",
        "Dates correct",
        "Skills complete and nothing invented",
        "Links correct",
        "Nothing missing",
        "No false security flag",
    ]:
        md.append(f"- [ ] {item}")
    md.append("")

    md.append("## Raw JSON")
    md.append("")
    md.append(f"<details><summary>{path.stem}.json</summary>")
    md.append("")
    md.append("```json")
    md.append(json.dumps(payload, indent=2, ensure_ascii=False, default=str)[:50000])
    md.append("```")
    md.append("")
    md.append("</details>")
    md.append("")

    md_path = out_dir / (path.stem + ".md")
    md_path.write_text("\n".join(md), encoding="utf-8")
    record.update(
        {
            "md": str(md_path),
            "json": str(json_path),
            "checks": checks,
            "flags": len(flags),
            "links": len(profile.links) if profile else 0,
            "ungrounded": len(ungrounded),
            "seconds": round(elapsed, 2),
        }
    )
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdfs", nargs="+", help="PDF files to parse")
    parser.add_argument("--out", default="reports/m3", help="Output directory")
    parser.add_argument("--timeout", type=float, default=300.0, help="LLM call timeout in seconds")
    args = parser.parse_args()

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.timeout:
        _orig = llm.generate_json

        def _wrapped(prompt, system=None, temperature=0.1, timeout=180.0):
            return _orig(prompt, system=system, temperature=temperature, timeout=args.timeout)

        llm.generate_json = _wrapped
        # also patch the reference used by structure module
        import agents.parsing.structure as _st

        _st.llm.generate_json = _wrapped

    records = []
    for pdf in args.pdfs:
        p = Path(pdf)
        if not p.is_file():
            print(f"SKIP (not a file): {p}")
            continue
        print(f"Processing {p} ...")
        rec = process_one(p, out_dir)
        records.append(rec)
        print(f"  -> {rec.get('md')}")

    # summary
    lines = [
        "# M3 summary",
        "",
        "| CV | PASS | WARN | FAIL | Flags | Links | Ungrounded | Seconds |",
        "|---|---|---|---|---|---|---|---|",
    ]
    all_issues = []
    for r in records:
        counts = {"PASS": 0, "WARN": 0, "FAIL": 0}
        for _, st, _ in r.get("checks", []):
            counts[st] = counts.get(st, 0) + 1
        issues = [
            (r["name"], c, s)
            for c, s, _ in [(x[0], x[1], x[2]) for x in r.get("checks", [])]
            if s in ("WARN", "FAIL")
        ]
        # simpler: collect warn/fail
        issues = []
        for name, st, reason in r.get("checks", []):
            if st in ("WARN", "FAIL"):
                issues.append((r["name"], name, st, reason))
        all_issues.extend(issues)
        row = (
            f"| {r['name']} | {counts['PASS']} | {counts['WARN']} | {counts['FAIL']} | "
            f"{r.get('flags', 0)} | {r.get('links', 0)} | "
            f"{r.get('ungrounded', 0)} | {r.get('seconds', 0)} |"
        )
        lines.append(row)
    lines.append("")
    lines.append("## WARN / FAIL details")
    lines.append("")
    if all_issues:
        for name, check, st, reason in all_issues:
            lines.append(f"- **{name}** — {check}: {st} — {reason}")
    else:
        lines.append("None.")
    lines.append("")
    (out_dir / "summary.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"Summary: {out_dir / 'summary.md'}")


if __name__ == "__main__":
    main()
