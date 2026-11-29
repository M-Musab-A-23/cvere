"""Character-span alignment and faithfulness checking for parsed job descriptions."""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .jd_schema import FaithfulnessReport, ParsedJobDescription

FAITHFULNESS_THRESHOLD = 0.85


def extract_json_object(raw: str) -> str:
    """Strip markdown code fences, prose wrappers, and trailing commas around a JSON object."""
    text = raw.strip()
    if not text:
        return text

    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", text, re.IGNORECASE)
    if fence_match:
        text = fence_match.group(1).strip()

    first_brace = text.find("{")
    last_brace = text.rfind("}")
    if first_brace != -1 and last_brace != -1 and last_brace > first_brace:
        text = text[first_brace : last_brace + 1]

    return re.sub(r",(\s*[}\]])", r"\1", text)


def parse_raw_span(value: Any) -> tuple[int, int] | None:
    """Coerce list/tuple/dict/string span formats into (start, end) or None."""
    if value is None or value == "" or value == "null" or value == []:
        return None
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError as exc:
            raise ValueError(f"source_span string could not be parsed: {value!r}") from exc
    if isinstance(value, dict):
        if "start" in value and "end" in value:
            value = (value["start"], value["end"])
        else:
            raise ValueError(f"source_span dict must contain 'start' and 'end', got {value!r}")
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise ValueError(f"source_span must be a 2-element [start, end] pair, got {value!r}")
    if value[0] is None and value[1] is None:
        return None
    if value[0] is None or value[1] is None:
        raise ValueError(f"source_span cannot have partial null bounds: {value!r}")
    try:
        start, end = int(value[0]), int(value[1])
    except (TypeError, ValueError) as exc:
        raise ValueError(f"source_span bounds must be integers, got {value!r}") from exc
    if start == 0 and end == 0:
        return None
    if start < 0 or end <= start:
        raise ValueError(f"source_span must satisfy 0 <= start < end, got [{start}, {end}]")
    return (start, end)


def align_span(
    source_text: str,
    quote: str,
    span: Any | None,
) -> tuple[int, int] | None:
    """Verify or recalculate exact [start, end] character offsets in source_text."""
    parsed_span = parse_raw_span(span)
    if not source_text or not quote:
        return parsed_span

    if parsed_span is not None:
        s, e = parsed_span
        if 0 <= s < e <= len(source_text) and source_text[s:e] == quote:
            return (s, e)

    idx = source_text.find(quote)
    if idx != -1:
        return (idx, idx + len(quote))

    lower_idx = source_text.lower().find(quote.lower())
    if lower_idx != -1:
        return (lower_idx, lower_idx + len(quote))

    if len(quote) > 30:
        prefix_idx = source_text.find(quote[:30])
        if prefix_idx != -1:
            return (prefix_idx, min(len(source_text), prefix_idx + len(quote)))

    return parsed_span


def check_faithfulness(parsed: ParsedJobDescription, source_text: str) -> FaithfulnessReport:
    """Verify character offset spans against source text to detect hallucinations."""
    from .jd_schema import FaithfulnessReport

    report = FaithfulnessReport()
    items_to_check: list[tuple[str, str, tuple[int, int] | None]] = []

    for r in parsed.responsibilities:
        items_to_check.append((f"responsibility:{r.id}", r.raw_quote or r.text, r.source_span))
    for m in parsed.minimum_qualifications:
        items_to_check.append((f"minimum_qual:{m.id}", m.raw_quote or m.text, m.source_span))
    for p in parsed.preferred_qualifications:
        items_to_check.append((f"preferred_qual:{p.id}", p.raw_quote or p.text, p.source_span))
    if parsed.experience_requirement.raw_quote:
        items_to_check.append(
            (
                "experience",
                parsed.experience_requirement.raw_quote,
                parsed.experience_requirement.source_span,
            )
        )
    if parsed.degree_requirement.raw_quote:
        items_to_check.append(
            ("degree", parsed.degree_requirement.raw_quote, parsed.degree_requirement.source_span)
        )
    for c in parsed.certifications:
        items_to_check.append((f"certification:{c.name}", c.raw_quote or c.name, c.source_span))

    report.total_items_checked = len(items_to_check)
    if report.total_items_checked == 0:
        report.faithfulness_score = 1.0
        report.is_faithful = True
        return report

    for item_type, quote, span in items_to_check:
        if not span or len(span) != 2:
            report.unaligned_spans.append(
                {"item": item_type, "quote": quote, "reason": "Missing or malformed span"}
            )
            continue

        s, e = span[0], span[1]
        if s < 0 or e > len(source_text) or s >= e:
            report.unaligned_spans.append(
                {
                    "item": item_type,
                    "quote": quote,
                    "span": [s, e],
                    "reason": "Span indices out of bounds",
                }
            )
            continue

        actual_slice = source_text[s:e]
        clean_slice = " ".join(actual_slice.split()).lower()
        clean_quote = " ".join(quote.split()).lower()

        if clean_slice == clean_quote or clean_quote in clean_slice or clean_slice in clean_quote:
            report.grounded_items += 1
        else:
            report.unaligned_spans.append(
                {
                    "item": item_type,
                    "expected_quote": quote,
                    "actual_slice": actual_slice,
                    "span": [s, e],
                    "reason": "Span text does not match expected quote",
                }
            )

    report.faithfulness_score = round(report.grounded_items / report.total_items_checked, 3)
    report.is_faithful = report.faithfulness_score >= FAITHFULNESS_THRESHOLD
    return report


def format_faithfulness_errors(report: FaithfulnessReport, max_items: int = 5) -> str:
    """Format ungrounded items into concrete retry instructions."""
    lines = [
        f"Faithfulness check failed ({report.grounded_items}/{report.total_items_checked} "
        f"grounded; score={report.faithfulness_score:.2f} < {FAITHFULNESS_THRESHOLD}). "
        f"Every 'raw_quote' MUST be an exact verbatim substring from the job description:"
    ]
    for issue in report.unaligned_spans[:max_items]:
        quote = issue.get("expected_quote") or issue.get("quote", "")
        lines.append(f"- {issue.get('item')}: {issue.get('reason')} ({quote!r})")
    return "\n".join(lines)
