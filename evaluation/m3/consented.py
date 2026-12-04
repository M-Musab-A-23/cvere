"""The consented set: real CVs from volunteers, labelled by hand (proposal, "Consented set").

The synthetic sets (make_parse_set, make_stress_set) show the parser handles the layouts they
were written for; only real CVs show how it does on the ones nobody predicted. This module
prepares and checks such a set; scoring is the usual runner:

    python -m evaluation.m3.consented init     --data data/eval/m3_consented
    python -m evaluation.m3.consented prelabel --data data/eval/m3_consented
    python -m evaluation.m3.consented check    --data data/eval/m3_consented
    python -m evaluation.m3.run_parse_eval --data data/eval/m3_consented --out OUT

The folder lives under data/, which git ignores: real CVs never enter the repository. Layout:

    cv01.pdf, cv02.docx, ...   the CVs, renamed to an opaque slug (never the person's name)
    consent.csv                slug, consent_date, withdrawn ("yes" removes the CV everywhere)
    labels.draft.json          written by `prelabel`: the parser's own reading, to correct
    labels.json                the corrected labels; every case carries "reviewed_by"

`prelabel` saves typing, but a draft anchors the reviewer on what the parser already found. The
protocol in evaluation/m3/README.md therefore asks for each case to be corrected against the CV
itself, field by field, and for a second person to label a fifth of the set from a blank form;
`check --agreement` compares the two.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

from .run_parse_eval import CV_SUFFIXES

DEFAULT_DATA = Path("data/eval/m3_consented")
CONSENT_FIELDS = ("slug", "consent_date", "withdrawn")
# The fields a label has, as make_parse_set writes them; the scorer reads these.
LABEL_SCALARS = ("name", "email", "phone", "location", "headline", "summary")
LABEL_LISTS = {
    "education": ("institution", "degree", "start", "end", "grade"),
    "experience": ("title", "organization", "start", "end"),
    "projects": ("name",),
    "publications": ("title", "venue", "year"),
    "certifications": ("name", "issuer", "date", "credential_id"),
}


def cvs(data: Path) -> dict[str, Path]:
    return {
        path.stem: path
        for path in sorted(data.iterdir())
        if path.suffix.lower() in CV_SUFFIXES and not path.name.startswith(".")
    }


def consent(data: Path) -> dict[str, dict]:
    path = data / "consent.csv"
    if not path.exists():
        return {}
    with path.open(encoding="utf-8", newline="") as handle:
        return {row["slug"].strip(): row for row in csv.DictReader(handle) if row.get("slug")}


def active(data: Path) -> dict[str, Path]:
    """CVs with a consent row that has not been withdrawn."""
    rows = consent(data)
    return {
        slug: path
        for slug, path in cvs(data).items()
        if slug in rows and (rows[slug].get("withdrawn") or "").strip().lower() != "yes"
    }


def draft_label(profile: dict) -> dict:
    """A label in the scorer's shape from a parsed profile, to be corrected by a person."""
    label: dict = {key: profile.get(key) for key in LABEL_SCALARS}
    for field, keys in LABEL_LISTS.items():
        label[field] = [
            {key: entry.get(key) for key in keys if entry.get(key)}
            for entry in profile.get(field) or []
        ]
    label["skills"] = list(profile.get("skills") or [])
    label["links"] = [
        {"url": link.get("url"), "kind": link.get("kind")}
        for link in profile.get("links") or []
        if link.get("source", "cv") == "cv"
    ]
    label["identifiers"] = []
    label["awards"] = list(profile.get("awards") or [])
    label["languages"] = list(profile.get("languages") or [])
    label["interests"] = list(profile.get("interests") or [])
    label["reviewed_by"] = None
    return label


def init(data: Path) -> None:
    data.mkdir(parents=True, exist_ok=True)
    path = data / "consent.csv"
    if not path.exists():
        with path.open("w", encoding="utf-8", newline="") as handle:
            csv.writer(handle).writerow(CONSENT_FIELDS)
    print(f"Put the CVs in {data} as cv01.pdf, cv02.docx, ... and list each in {path}.")


def prelabel(data: Path) -> None:
    from .run_parse_eval import evaluate_cv

    labels_path = data / "labels.json"
    done = json.loads(labels_path.read_text(encoding="utf-8")) if labels_path.exists() else {}
    drafts = {}
    for slug, path in active(data).items():
        if slug in done:
            continue
        record = evaluate_cv(path)
        drafts[slug] = draft_label(record.get("profile") or {})
        print(f"{slug:<10} {'drafted' if record.get('profile') else record.get('error')}")
    (data / "labels.draft.json").write_text(
        json.dumps(drafts, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"Correct each case against its CV, set reviewed_by, and move it into {labels_path}.")


def _agreement(first: dict, second: dict) -> float | None:
    """Share of label fields two reviewers filled identically, over the cases both labelled."""
    from . import metrics as m

    scores = []
    for slug in sorted(set(first) & set(second)):
        report = m.evaluate_case(first[slug], second[slug])
        f1s = [s[2] for s in report["entries"].values() if s[2] is not None]
        parts = [report["contact_accuracy"], *f1s]
        parts = [p for p in parts if p is not None]
        if parts:
            scores.append(sum(parts) / len(parts))
    return sum(scores) / len(scores) if scores else None


def check(data: Path, agreement: Path | None = None) -> list[str]:
    """Problems that must be fixed before the set is scored; empty when it is ready."""
    problems: list[str] = []
    rows = consent(data)
    files = cvs(data)
    labels_path = data / "labels.json"
    labels = json.loads(labels_path.read_text(encoding="utf-8")) if labels_path.exists() else {}
    for slug in files:
        if slug not in rows:
            problems.append(f"{slug}: no consent row; remove the file or record the consent")
    for slug, row in rows.items():
        withdrawn = (row.get("withdrawn") or "").strip().lower() == "yes"
        if withdrawn and (slug in files or slug in labels):
            problems.append(f"{slug}: consent withdrawn; delete its file and its label")
        if not (row.get("consent_date") or "").strip() and not withdrawn:
            problems.append(f"{slug}: consent row has no date")
    for slug in active(data):
        if slug not in labels:
            problems.append(f"{slug}: not labelled yet")
        elif not labels[slug].get("reviewed_by"):
            problems.append(f"{slug}: label not reviewed (reviewed_by is empty)")
    for slug in labels:
        if slug not in files:
            problems.append(f"{slug}: labelled but no CV file")
    if len(active(data)) < 20:
        problems.append(f"{len(active(data))} CVs; the proposal plans 20 to 50")
    if agreement is not None:
        second = json.loads(agreement.read_text(encoding="utf-8"))
        value = _agreement(labels, second)
        shared = len(set(labels) & set(second))
        print(f"Inter-annotator agreement over {shared} CVs: {value:.2f}" if value else "")
        if shared * 5 < len(labels):
            problems.append(f"second labels cover {shared} CVs; plan at least a fifth")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("init", "prelabel", "check"))
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--agreement", type=Path, help="a second reviewer's labels.json")
    args = parser.parse_args(argv)
    if args.command == "init":
        init(args.data)
        return 0
    if args.command == "prelabel":
        prelabel(args.data)
        return 0
    problems = check(args.data, args.agreement)
    for problem in problems:
        print(problem)
    print("Ready to score." if not problems else f"{len(problems)} problems.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
