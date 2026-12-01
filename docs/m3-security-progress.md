# M3 security (prompt injection) — progress

Part 1 of 3 complete. This file is the handoff for Parts 2 and 3; they should read it
instead of re-auditing M3.

## What was built

### `agents/parsing/security.py` (new) — detection engine
Public API:
- `color_luminance(color) -> float`
- `classify_visibility(span, page_rects=None, page_images=None, page_size=None) -> (str, str)`  -> visibility in {STRONG, WEAK, VISIBLE}, plus method string
- `fold_text(s) -> str`  (length-preserving lower + homoglyph fold)
- `detect_content(text) -> (tier, matches)`  tier in {'A','B',None}; matches list of (tier, name, start, end)
- `strip_invisible(text) -> (cleaned, count, kinds)`
- `build_clean_text(text, spans=None, extra_sources=None, page_rects=None, page_images=None, page_sizes=None) -> (clean_text, quarantine, flags)`
- `spans_from_lines(lines) -> list[dict]`
- Constants: `INVISIBLE_CHARS`, `HOMOGLYPHS`, `ZERO_WIDTH_CHARS`, `BIDI_CHARS`, `TAG_CHARS`, `ROMAN_URDU_TIER_A`, `ROMAN_URDU_TIER_B`

### `agents/parsing/schema.py`
- Added `ParseFlag` (type, severity LOW/MEDIUM/HIGH, snippet, page, bbox, method, action_taken). Deliberately outside `Profile`; the LLM schema has no flags field.

### `agents/parsing/text.py`
- `Word` gained `size`, `fontname`, `color`.
- `Line` gained `size`, `fontname`, `color`.
- `group_lines` aggregates per-line size (min) and lightest color.
- `Document` gained `rects`, `images`, `page_sizes`, `metadata`, `extra_texts`.

### `agents/parsing/extract.py`
- `extract_words` now passes `extra_attrs=["fontname","size","non_stroking_color","stroking_color"]`.
- Collects `page.rects`, `page.images`, page sizes.
- Collects non-body sources into `Document.extra_texts`: metadata (doc info), link annotations (anchor + URI), form-field/widget annotations. Bookmarks/outline and XMP are not exposed by pdfplumber and are skipped (limitation).
- `build_clean_text` is NOT called here yet; Part 2 wires it.

## ParseFlag definition
See `agents/parsing/schema.py::ParseFlag`. Fields: type, severity (LOW/MEDIUM/HIGH), snippet (max 300), page, bbox, method, action_taken.

## Decisions / deviations
- Used pdfplumber only; no PyMuPDF or OCR (matches smallest-diff goal).
- Background lookup uses pdfplumber rects (fill + non_stroking_color); no pixel rendering.
- Visibility uses heuristics (size thresholds, off-page, near-white vs. rect luminance, image cover). Render+OCR diff deferred.
- Unicode: strip invisible chars from clean_text (LOW flag); fold homoglyphs only inside detection (`fold_text`), never in stored text.
- Content patterns: high-precision Tier A list + Tier B list; Roman Urdu in two clearly separated constants (`ROMAN_URDU_TIER_A/B`) for review.
- `detect_content` uses override-phrase + evaluation-directive presence in the same span (approximation of "same sentence").
- Extra sources are scanned but never added to clean_text.
- `classify_visibility` returns (visibility, method) tuple.

## Part 2 (complete)

### What changed
- `agents/parsing/schema.py`: `Link` gained `status: Literal["ok","blocked"]` (default "ok").
- `agents/parsing/links.py`: added `scan_links(links) -> list[ParseFlag]` (mutates `link.status`, returns flags). Blocked: bad scheme, userinfo, private/loopback/link-local (incl. decimal/hex/octal disguised IPs). Passed-with-flag: punycode (LOW), known shorteners (MEDIUM), anchor-vs-target mismatch (MEDIUM or HIGH). `URL_SHORTENERS`, `_host_is_blocked`, `_host_from_anchor` helpers.
- `agents/parsing/structure.py`: LLM now receives only `clean_text` (wrapped in `<cv>` with delimiter neutralisation + untrusted-data system-prompt clause). `ParseResult` gained `clean_text`, `quarantine`, `flags`; `quality()` reports `flags`/`flag_types`. Link flags merged.
- `backend/app/handlers.py`: computes and stores security outputs (clean_text, quarantine, parse_flags) plus link flags; audit `cv_parsed` detail gets `flag_count` + `flag_types`.
- `backend/app/parse_service.py`: `finish_parse` stores `clean_text`, `quarantine`, `parse_flags`; audit detail flag_count/types.
- `backend/app/routers/applications.py`: `_to_out` keeps `parse_flags` for recruiter, drops `raw_text`/`clean_text`/`quarantine`.

### M5 verification (file:line)
- localhost/private IP + disguised forms: `agents/verification/http.py:69-90` (`_public_address`), `http.py:92-112` (`check_host`), `http.py:114-128` (`resolve_public`).
- redirects: `http.py:36` (`MAX_REDIRECTS=2`), `http.py:288-292` (manual follow with per-hop check).
- timeout: `http.py:35` (`TIMEOUT_SECONDS=10.0`), `http.py:321-322` (`TimeoutException`).
- size cap: `http.py:37` (`MAX_BYTES`), `http.py:308-313`.
- DNS rebinding: `http.py:114-128`, `http.py:335-339` (`_pinned_url`).
Conclusion: M5 already covers these; Part 2 did not duplicate.

### Deviations
- Link anchor mismatch severity HIGH when anchor looks like a different domain, else MEDIUM.
- `clean_text` recomputed in handler (deterministic) for storage, since `structure_profile_with_error` keeps 2-tuple return for monkeypatch compatibility.
- D6 deferrals documented below.

### Part 3 (complete)

### What changed
- `backend/tests/security_fixtures.py` (new): 16 programmatic PDF builders (12 adversarial + 4 clean).
- `scripts/make_security_fixtures.py` (new): writes the fixtures to `data/eval/security_fixtures/`.
- `backend/tests/test_parsing_security_fixtures.py` (new): 18 integration tests.
- `docs/m3-security.md` (new): threat model, limitations, panel Q&A.
- Progress file updated.

### Test results
- Full backend suite: 1691 passed, 6 skipped (see final run).

### Deviations
- Zero-width fixture required a Unicode TTF font (Arial) instead of Helvetica.
- Link-annotation fixture uses a Tier A phrase so it is actually redacted.
- Recruiter UI for parse_flags (shortlisting + audit log).
- Adversarial PDF tests (white-on-white, tiny font, etc.).
- Injection scanning of fetched pages is deferred; enforced by test `test_no_fetched_content_passed_to_llm`.
- Render+OCR diff, pixel comparison, classifier detection, citation-validation (M4) deferred.
- Limitations to address later: bookmarks/outline, XMP, image-coverage detection (best effort), render-mode/opacity (not exposed by pdfplumber).
