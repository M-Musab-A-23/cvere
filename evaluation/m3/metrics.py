"""Pure metrics for the parsing evaluation. No model and no database."""

from __future__ import annotations

import re
from urllib.parse import urlsplit

from agents.parsing.links import dedupe_key


def _norm(value) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip().lower()
    return text.strip(" .,;:|-–—")


def _url_key(url: str | None) -> str:
    if not url:
        return ""
    return dedupe_key(url)


def _match(predicted: dict, truth: dict, keys: tuple[str, ...]) -> bool:
    return any(
        _norm(predicted.get(key)) == _norm(truth.get(key)) and _norm(truth.get(key)) for key in keys
    )


def scalar_accuracy(
    predicted: dict, truth: dict, fields: tuple[str, ...]
) -> dict[str, bool | None]:
    """Score the fields the labels actually state; an unlabelled field is skipped."""
    result: dict[str, bool | None] = {}
    for field in fields:
        expected = _norm(truth.get(field))
        result[field] = None if not expected else _norm(predicted.get(field)) == expected
    return result


def entry_scores(
    predicted: list[dict], truth: list[dict], keys: tuple[str, ...]
) -> tuple[float | None, float | None, float | None]:
    """Recall, precision and F1 for one list of entries, matched on any identifying key."""
    if not truth and not predicted:
        return None, None, None
    matched = sum(1 for item in truth if any(_match(p, item, keys) for p in predicted))
    recall = matched / len(truth) if truth else None
    precision = matched / len(predicted) if predicted else None
    if recall is None or precision is None or recall + precision == 0:
        f1 = 0.0 if truth and predicted else None
    else:
        f1 = 2 * recall * precision / (recall + precision)
    return recall, precision, f1


def skill_scores(
    predicted: list[str], truth: list[str]
) -> tuple[float | None, float | None, float | None]:
    if not truth and not predicted:
        return None, None, None
    predicted_set = {_norm(value) for value in predicted if _norm(value)}
    truth_set = {_norm(value) for value in truth if _norm(value)}
    overlap = predicted_set & truth_set
    recall = len(overlap) / len(truth_set) if truth_set else None
    precision = len(overlap) / len(predicted_set) if predicted_set else None
    if recall is None or precision is None or recall + precision == 0:
        f1 = 0.0 if truth_set and predicted_set else None
    else:
        f1 = 2 * recall * precision / (recall + precision)
    return recall, precision, f1


def link_scores(predicted: list[dict], truth: list[dict]) -> dict[str, float | None]:
    predicted_by_key = {_url_key(link.get("url")): link for link in predicted if link.get("url")}
    truth_by_key = {_url_key(link.get("url")): link for link in truth if link.get("url")}
    overlap = set(predicted_by_key) & set(truth_by_key)
    recall = len(overlap) / len(truth_by_key) if truth_by_key else None
    precision = len(overlap) / len(predicted_by_key) if predicted_by_key else None
    f1 = (
        2 * recall * precision / (recall + precision)
        if recall and precision
        else (0.0 if truth_by_key and predicted_by_key else None)
    )
    kind_correct = sum(
        1
        for key in overlap
        if (predicted_by_key[key].get("kind") or "other")
        == (truth_by_key[key].get("kind") or "other")
    )
    kind_accuracy = kind_correct / len(overlap) if overlap else None
    return {
        "recall": recall,
        "precision": precision,
        "f1": f1,
        "kind_accuracy": kind_accuracy,
        "false_positives": sorted(set(predicted_by_key) - set(truth_by_key)),
        "missed": sorted(set(truth_by_key) - set(predicted_by_key)),
    }


def identifier_scores(predicted: list[dict], truth: list[str]) -> dict[str, float | None]:
    predicted_keys = {_url_key(link.get("url")) for link in predicted if link.get("url")}
    truth_keys = {_url_key(url) for url in truth if url}
    found = len(predicted_keys & truth_keys)
    return {
        "recall": found / len(truth_keys) if truth_keys else None,
        "found": found,
        "total": len(truth_keys),
    }


def host(url: str | None) -> str:
    return (urlsplit(url or "").hostname or "").removeprefix("www.")


def evaluate_case(predicted: dict, truth: dict) -> dict:
    """Score one parsed profile against its labels."""
    contacts = scalar_accuracy(predicted, truth, ("name", "email", "phone", "location", "headline"))
    result: dict = {
        "contacts": contacts,
        "contact_accuracy": (
            sum(value for value in contacts.values() if value is not None)
            / sum(1 for value in contacts.values() if value is not None)
            if any(value is not None for value in contacts.values())
            else None
        ),
        "entries": {},
        "links": link_scores(predicted.get("links") or [], truth.get("links") or []),
        "identifiers": identifier_scores(
            predicted.get("links") or [], truth.get("identifiers") or []
        ),
        "skills": skill_scores(predicted.get("skills") or [], truth.get("skills") or []),
    }
    for field, keys in (
        ("education", ("institution", "degree")),
        ("experience", ("title", "organization")),
        ("projects", ("name",)),
        ("publications", ("title",)),
        ("certifications", ("name",)),
    ):
        result["entries"][field] = entry_scores(
            predicted.get(field) or [], truth.get(field) or [], keys
        )
    return result


def aggregate(reports: list[dict]) -> dict:
    """Macro averages over the cases, ignoring a metric a case does not exercise."""

    def mean(values):
        values = [value for value in values if value is not None]
        return sum(values) / len(values) if values else None

    fields = ("name", "email", "phone", "location", "headline")
    entries = ("education", "experience", "projects", "publications", "certifications")
    return {
        "cases": len(reports),
        "contacts": {field: mean([r["contacts"].get(field) for r in reports]) for field in fields},
        "contact_accuracy": mean([r["contact_accuracy"] for r in reports]),
        "entries": {
            field: {
                "recall": mean([r["entries"][field][0] for r in reports]),
                "precision": mean([r["entries"][field][1] for r in reports]),
                "f1": mean([r["entries"][field][2] for r in reports]),
            }
            for field in entries
        },
        "skills": {
            "recall": mean([r["skills"][0] for r in reports]),
            "precision": mean([r["skills"][1] for r in reports]),
            "f1": mean([r["skills"][2] for r in reports]),
        },
        "links": {
            "recall": mean([r["links"]["recall"] for r in reports]),
            "precision": mean([r["links"]["precision"] for r in reports]),
            "f1": mean([r["links"]["f1"] for r in reports]),
            "kind_accuracy": mean([r["links"]["kind_accuracy"] for r in reports]),
        },
        "identifiers": {
            "recall": mean([r["identifiers"]["recall"] for r in reports]),
            "found": sum(r["identifiers"]["found"] for r in reports),
            "total": sum(r["identifiers"]["total"] for r in reports),
        },
    }


TARGETS = {
    "contact_accuracy": 0.95,
    "link_recall": 0.90,
    "link_precision": 0.90,
    "entry_f1": 0.80,
    "identifier_recall": 0.90,
}


def meets_targets(summary: dict) -> dict[str, bool]:
    entry_f1 = [
        summary["entries"][field]["f1"]
        for field in summary["entries"]
        if summary["entries"][field]["f1"] is not None
    ]
    return {
        "contact_accuracy": (summary["contact_accuracy"] or 0) >= TARGETS["contact_accuracy"],
        "link_recall": (summary["links"]["recall"] or 0) >= TARGETS["link_recall"],
        "link_precision": (summary["links"]["precision"] or 0) >= TARGETS["link_precision"],
        "entry_f1": bool(entry_f1) and sum(entry_f1) / len(entry_f1) >= TARGETS["entry_f1"],
        "identifier_recall": (summary["identifiers"]["recall"] or 0)
        >= TARGETS["identifier_recall"],
    }
