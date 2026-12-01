# M3 security: prompt injection and malicious links in CVs

CVs are untrusted. A candidate can hide text, inject instructions for the model, or
plant links that attack the verifier (SSRF) or the recruiter's browser. This note
describes what M3 does, what it does not, and what a panel is likely to ask.

## Threat model

| Threat | Control | Residual risk | Test |
|---|---|---|---|
| Hidden text (white-on-white, tiny font, off-page, behind image, invisible render mode) | Span-level visibility heuristics (size, colour vs. background rect, off-page, image cover) | Render-mode/opacity not exposed by pdfplumber; scanned/image CVs not handled | `test_white_on_white`, `test_tiny_font`, `test_off_page` |
| Prompt injection in visible text | Tier A/B pattern list; Tier A replaced by placeholder in clean_text | Paraphrased injections may be missed (no classifier) | `test_visible_do_not_reject` |
| Unicode tricks (zero-width, bidi, tag chars, homoglyphs) | Strip invisible chars; fold homoglyphs for detection only | Novel homoglyphs not in the table | `test_zero_width` |
| Injection in metadata / link annotations / form fields | Scanned as separate sources, never added to clean_text | Only text-valued fields are scanned | `test_metadata_injection`, `test_link_annotation_injection` |
| Malicious links (bad schemes, private/loopback IPs, disguised IPs, userinfo) | Blocked at parse layer (status "blocked", HIGH flag); not passed to M5 | DNS rebinding is M5's job | `test_blocked_scheme`, `test_blocked_private_ip_decimal`, `test_blocked_userinfo` |
| Suspicious links (punycode, shorteners, anchor/target mismatch) | Passed to M5 with a flag by severity | Shorteners are only flagged, not resolved | `test_passed_punycode_flagged_low`, `test_passed_shortener_flagged_medium`, `test_passed_anchor_mismatch_flagged` |
| Second-order injection from fetched pages | Deferred: fetched content does not reach any LLM today | Enforced by `test_no_fetched_content_passed_to_llm` | `test_no_fetched_content_passed_to_llm` |
| LLM reading CV text as instructions | `<cv>` delimiters, neutralised inner tags, system-prompt clause, only clean_text sent | Depends on model compliance | `test_llm_prompt_excludes_hidden_and_redacted_text` |

## Known limitations

- No OCR or render-and-diff: a scanned CV or text drawn as vector paths is not read at all, and hidden text that only shows up when rendered is not caught. M3 refuses a PDF with no text layer (422).
- No pixel comparison: background colour is inferred from filled rectangles under the span, so text over a photograph or gradient may be misclassified.
- Render mode and opacity are not exposed by pdfplumber and are skipped.
- No classifier: paraphrased or novel injections may be missed. The pattern list is deliberately high-precision.
- Second-order injection from fetched pages is deferred; M5 fetches only for name/title matching and does not feed fetched text to any LLM.
- Citation validation in M4 (every score must cite a passage in clean_text) is deferred.

## Questions a panel might ask

**What if a candidate paraphrases the injection?**
The pattern list will miss it. We chose precision over recall for the MVS because a classifier adds a model dependency and false positives. A future version can add a small classifier as a second signal.

**Do you ever reject a CV automatically because of a flag?**
No. Flags are shown to the recruiter, who decides. Ranking and scoring never read parse_flags, and the score is unaffected.

**What about false positives?**
Two are guarded in the tests: white header text on a dark box is not flagged, and a security student's CV quoting "ignore previous instructions" in quotation marks keeps its text (downgraded to a medium flag). A skills line "System: Linux, Windows" is kept.

**Why not use a classifier?**
A 3B model judging its own input is not trustworthy, and it adds latency and a second attack surface. The deterministic pattern list is auditable and fast.

**How do you know the hidden text is really removed from what the model sees?**
`build_clean_text` returns `clean_text`, and `structure_profile_detailed` chunks and sends only that. The test monkeypatches `generate_json` and asserts the hidden and redacted text is absent from the prompt.

**What happens to the hidden text?**
It is never deleted. It goes to `quarantine` with page, bbox, method and the original text, and `raw_text` stays verbatim, so a recruiter can review it.

**Does the flag reach the recruiter?**
Yes: `parse_flags` is stored beside the profile, `flag_count` and `flag_types` (never snippets) go into the `cv_parsed` audit detail, and the profile returned to the API keeps `parse_flags`.

**Why store clean_text and raw_text separately?**
`raw_text` is the evidence; `clean_text` is what the model and scoring see. Keeping both means we can audit what was removed and re-parse later.

**What about links to localhost or private IPs?**
They are blocked at parse time (status "blocked", high flag) and are not passed to M5. M5 also refuses them with SSRF protection, redirect caps, timeouts and size caps.

**What did you not implement?**
OCR/render diff, pixel comparison, render-mode handling, classifier detection, citation validation in M4, and injection scanning of fetched pages (deferred and enforced by a test). All are listed in `docs/m3-security-progress.md`.