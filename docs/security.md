# Security

How CVere protects candidate data and hiring decisions: the threat model, the controls in place
mapped to the OWASP Top 10 (2021), the tests that hold them, the automated checks in CI, and what
is not covered.

## Threat model

### Assets

| Asset | Where it lives | Why it matters |
| --- | --- | --- |
| Candidate data: CVs, profiles, contact details, voluntary demographic answers | `UPLOAD_DIR`, the `profiles`, `candidates`, `applications` and `demographic_responses` tables | Personal data; leaking it harms the candidate and breaks the consent they gave. Demographics must never reach a decision. |
| Decisions and their evidence: assessments, scorecards, decision packets, offers | the database, `OFFER_DIR` | A changed score or decision is unfair to a candidate; an offer letter names their pay. |
| Credentials: password hashes, session tokens, status-link tokens, `SECRET_KEY`, `GITHUB_TOKEN`, the database password | the `users` and `sessions` tables, the hashes on applications, invitations and offers, `.env` | Whoever holds them acts as a recruiter, an admin or a candidate. |
| The audit log | the `audit_logs` table | The record of who saw a CV, who decided and why. |

### Actors

- **Visitors and candidates** (anonymous): read the careers site, apply with a PDF, Word or image CV, and use the
  status link they were given to book interviews, answer an offer, ask for a review, or give or
  remove demographic answers.
- **Interviewers, recruiters, admins** (logged in): see what their role allows
  (`backend/tests/test_route_protection.py` holds the matrix).
- **An attacker on the internet**: uploads crafted files, guesses passwords and links, makes a
  logged-in user's browser send requests (CSRF), frames the app (clickjacking), or plants content
  in a CV or a linked page that the verifier or the model reads.
- **An insider or a stolen laptop**: a staff member reaching beyond their role, or someone holding
  a copy of the database or of the server's files.
- **The supply chain**: a vulnerable Python or npm package.

### Entry points

| Entry point | Code |
| --- | --- |
| Public JSON API under `/api/public/...`, the application form `POST /api/jobs/{id}/applications`, `POST /api/auth/login` | `backend/app/routers/public*.py`, `backend/app/routers/applications.py`, `backend/app/routers/auth.py` |
| The protected JSON API for staff | `backend/app/routers/` |
| Uploaded CVs (PDF, Word, PNG or JPEG), read by pdfplumber, a defusedxml Word reader, an OCR engine and the model | `backend/app/routers/applications.py`, `backend/app/image_cv.py`, `agents/parsing/` |
| Outbound requests of the verifier (links in a CV, Crossref, arXiv, GitHub) | `agents/verification/` |
| The local model (Ollama) | `backend/app/llm.py` |
| The built front end, when served by the API (`FRONTEND_DIST`) | `backend/app/frontend.py` |
| Configuration: `.env` and the environment | `backend/app/config.py` |

## Controls, by OWASP Top 10 (2021) category

### A01 Broken Access Control

| Control | Where |
| --- | --- |
| Every route needs a role unless it is on a short public allowlist; a test walks the route table and fails for an unprotected route, and checks every route against the role matrix | `backend/app/auth.py` (`require_role`), `backend/tests/test_route_protection.py` |
| Interviewers see only the jobs they are assigned to and only applications at the interview stage | `backend/app/access.py` |
| CSRF: a double-submit token in a header and a cookie, an HMAC of the session token under `SECRET_KEY`; cookies are `SameSite=Lax`, the session cookie `HttpOnly` | `backend/app/auth.py`, `backend/app/routers/auth.py` |
| CORS only for the exact origins in `CORS_ORIGINS`, with credentials only for them; a wildcard is refused at startup | `backend/app/main.py`, `backend/app/security_headers.py` (`StrictCORSMiddleware`), `backend/app/config.py` |
| Clickjacking: `frame-ancestors 'none'` and `X-Frame-Options: DENY` everywhere except the PDFs, which only this origin may frame | `backend/app/security_headers.py` |
| Uploaded and generated files are reachable only through the protected endpoints: stored outside any served folder (checked at startup), under generated names | `backend/app/storage.py`, `backend/app/routers/candidate.py` |
| Candidates reach their own application only through a random status link; only its SHA-256 is stored | `backend/app/routers/public.py` |

### A02 Cryptographic Failures

| Control | Where |
| --- | --- |
| Passwords hashed with argon2id | `backend/app/auth.py` |
| Session and status-link tokens are random (`secrets`) and stored only as SHA-256 | `backend/app/auth.py`, `backend/app/routers/public.py`, `backend/app/offer_service.py` |
| HSTS on every response not to localhost; the session cookie is `Secure` off localhost, and `COOKIE_SECURE=false` is refused in production | `backend/app/security_headers.py`, `backend/app/auth.py`, `backend/app/startup_checks.py` |
| No response carries a password hash, a token hash or session data (see the tests below) | `backend/tests/test_sensitive_data.py`, `backend/tests/conftest.py` |

### A03 Injection

| Control | Where |
| --- | --- |
| All database access through SQLAlchemy with bound parameters; no SQL is built from input | `backend/app/` |
| Content-Security-Policy for the front end without inline scripts (`script-src 'self'`), `object-src` and `base-uri` limited; React escapes text it renders | `backend/app/security_headers.py`, `frontend/` |
| PDFs with JavaScript, launch actions, embedded files or embedded media are refused at upload | `backend/app/pdf_safety.py` |
| Word files with macros, remote templates, embedded objects, too many parts or a compression ratio above 120 (zip bomb) are refused at upload; the file type is read from its bytes, never its name | `backend/app/docx_safety.py`, `backend/app/routers/applications.py` |
| An image CV is re-encoded (metadata dropped, at most 40 million pixels and 4000 px on a side) into a one page PDF before anything reads it | `backend/app/image_cv.py` |
| Text a reader cannot see, and instructions to the screening system, are removed from the text the model reads and kept, flagged, for the recruiter; the model prompt contains only the cleaned text | `agents/parsing/security.py`, `agents/parsing/pixels.py`, `agents/parsing/paraphrase.py`, [m3-security.md](m3-security.md) |
| Links with an unsafe scheme, a private or encoded IP address or embedded credentials are blocked at parse time, never fetched and never attached to a project | `agents/parsing/security.py`, `agents/parsing/links.py` |
| XML in Word files is parsed with defusedxml | `agents/parsing/docx_extract.py` |
| XML from arXiv parsed with defusedxml (no entity expansion, no external entities) | `agents/verification/publication.py` |
| Model answers are parsed as JSON against a schema and never executed | `agents/`, `backend/app/llm.py` |

### A04 Insecure Design

| Control | Where |
| --- | --- |
| People make every decision; the agents only gather and check evidence; an offer decision takes effect only when a second person approves it | `backend/app/decision_service.py` |
| Identity is blinded during scoring; demographic answers are kept apart from every decision path | `agents/assessment/blind.py`, `backend/app/fairness/`, `docs/fairness.md` |
| Request bodies limited to `MAX_REQUEST_BYTES` (6 MB), CVs to 5 MB and 30 pages, Word files to 1000 parts and 60 MB uncompressed | `backend/app/errors.py`, `backend/app/routers/applications.py`, `backend/app/pdf_safety.py` |
| Login throttling per email and per IP address | `backend/app/routers/auth.py` |

### A05 Security Misconfiguration

| Control | Where |
| --- | --- |
| Security headers on every response: CSP by response type, `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy` (camera, microphone, geolocation off), `Cross-Origin-Opener-Policy: same-origin` | `backend/app/security_headers.py` |
| Errors: 422 lists only `loc`, `msg`, `type` (never the submitted value); an unexpected error is a plain 500; file system paths are removed from every error text, sent or stored | `backend/app/errors.py`, `backend/app/worker.py`, `backend/app/parse_service.py` |
| Production refuses to start with an empty or default `SECRET_KEY`, a default database password, insecure cookies, or http/localhost origins; it has no `/docs` | `backend/app/startup_checks.py`, `backend/app/main.py` |
| Stored files are `0600` in `0700` folders | `backend/app/storage.py` |
| Every setting is documented | `.env.example`, checked by `backend/tests/test_startup_checks.py` |

### A06 Vulnerable and Outdated Components

| Control | Where |
| --- | --- |
| `pip-audit` on both requirements files and `npm audit --audit-level=high` on every pull request | `.github/workflows/security.yml` (`deps-audit`) |

### A07 Identification and Authentication Failures

| Control | Where |
| --- | --- |
| Minimum password length, a one-time password that must be changed, login throttling, timing-safe check of unknown emails, sliding session expiry, other sessions ended on a password change or reset and all of them on deactivation | `backend/app/auth.py`, `backend/app/routers/auth.py`, `backend/app/routers/users.py` |

### A08 Software and Data Integrity Failures

| Control | Where |
| --- | --- |
| Uploaded PDFs and Word files are checked before they are stored; generated offer letters never change after sending | `backend/app/pdf_safety.py`, `backend/app/docx_safety.py`, `backend/app/offer_service.py` |
| The gitleaks binary in CI is checked against its published SHA-256; lockfile installs (`npm ci`) | `.github/workflows/security.yml`, `.github/workflows/ci.yml` |
| Commit hygiene check on every pull request | `scripts/commit_hygiene.py` |

### A09 Security Logging and Monitoring Failures

| Control | Where |
| --- | --- |
| Audit log of logins (failed ones with the IP), CV views, decisions, approvals, offers and user changes | `backend/app/audit.py`, `backend/app/routers/activity.py` |
| Unexpected errors are logged with their traceback on the server | `backend/app/errors.py` |

### A10 Server-Side Request Forgery

| Control | Where |
| --- | --- |
| The verifier fetches only http(s), never a private, loopback, link-local, multicast or reserved address (checked after DNS resolution), with a per-domain rate limit; `GITHUB_TOKEN` is only sent to api.github.com | `agents/verification/http.py`, `agents/verification/github.py`, `backend/tests/test_verification_http.py` |

## Security tests

| Test file | What it holds |
| --- | --- |
| `backend/tests/test_security_headers.py` | The headers on API, error, PDF, front end and documentation responses; HSTS off on localhost only; the CV and offer letter `Content-Disposition` and framing |
| `backend/tests/test_upload_security.py` | Crafted PDFs (open action, document and page JavaScript, embedded files, file attachments, launch actions, escaped names, JavaScript in an object stream, an unparseable file) are refused; the 30-page limit; random names and `0600`/`0700` permissions; storage inside a served folder refuses to start |
| `backend/tests/test_parsing_docx.py` | A Word CV is read like a PDF; macros, remote templates and a zip bomb are refused; a legacy .doc or random zip is not a Word CV; text Word hides is quarantined |
| `backend/tests/test_parsing_security.py`, `test_parsing_pixels.py`, `test_parsing_visibility.py` | Hidden text (size, colour, off page, opacity, render mode, painted over), tier A and B instructions, reworded and Urdu injections, zero width and homoglyph tricks, the quarantine matrix, blocked and flagged links, no fetched content or flags reaching the model |
| `backend/tests/test_m3_downstream.py` | An image is re-encoded without its metadata; OCR is required for images; cited passages are checked and served to staff only, with an audit entry |
| `backend/tests/test_error_responses.py` | 422 shape without input echo, the plain 500, path redaction, the body size limit (declared and chunked) |
| `backend/tests/test_sensitive_data.py` and the `_no_secrets_in_responses` fixture in `backend/tests/conftest.py` | No response schema names a secret; every JSON response the whole suite receives is scanned for secret keys, argon2 hashes and the session token |
| `backend/tests/test_cors.py` | Allowed and refused origins, methods and headers; wildcard origins refused |
| `backend/tests/test_startup_checks.py` | Production refuses default or short `SECRET_KEY` and the other unsafe settings; `.env.example` documents every setting |
| `backend/tests/test_route_protection.py`, `backend/tests/test_auth.py`, `backend/tests/test_access.py` | Route protection, roles, CSRF, sessions, login throttling |
| `backend/tests/test_verification_http.py`, `backend/tests/test_verification_links.py` | SSRF guard; XML entity attacks in arXiv replies |

## Automated checks in CI

`.github/workflows/security.yml` runs on every pull request to `main` and every push to it:

- **sast**: bandit on `backend/` and `agents/`, failing on any finding of medium severity or
  higher. A false positive is silenced on its line with `# nosec <test id>` and a comment that says
  why; there is one, the `0.0.0.0` destination in the SSRF guard's tests.
- **deps-audit**: `pip-audit` on `backend/requirements.txt` and `backend/requirements-dev.txt`,
  and `npm audit --audit-level=high` in `frontend/`.
- **secrets-scan**: gitleaks on the commits of the pull request (or of the push).

## Deployment checklist

1. `ENVIRONMENT=production`, a random `SECRET_KEY` of at least 32 characters, a strong database
   password, https `PUBLIC_BASE_URL` and `CORS_ORIGINS`.
2. Serve over https only (a reverse proxy that terminates TLS); either set `FRONTEND_DIST` so the
   API serves the built front end with its headers, or copy the front end policy from
   `backend/app/security_headers.py` into the web server that serves it.
3. Keep `UPLOAD_DIR` and `OFFER_DIR` outside every folder the web server serves, on a disk only
   the server's user can read, and back them up with the database.

## Residual risks

- **Prompt injection.** A CV or a page it links to can carry text written to steer the model.
  Hidden text and known or reworded instructions are removed from what the model reads, and the
  flags go to the recruiter ([m3-security.md](m3-security.md)), but detection is rule based: a
  rewording that avoids every pattern can reach the model. The model only proposes levels and
  evidence, its answers are validated, a person decides, and an offer needs a second person's
  approval; a manipulated assessment can still mislead a reviewer who does not read the evidence.
  The detection is measured only on a synthetic set, not on real CVs.
- **Parser bugs.** pdfplumber, pdfminer, pypdfium2, the Word XML reader and the OCR engine parse untrusted files in the server process. The
  active-content check refuses known dangerous features, not every malformed file; a parser bug
  could still crash or slow a worker (jobs have timeouts). Running the parse worker in a sandbox
  is not done.
- **The raw-byte check skips stream contents.** A file the structural parser cannot read, with
  JavaScript only inside a compressed object stream, is not refused by either check; such a file
  is also unreadable to the text extraction and is marked failed.
- **The viewer's own security.** A CV is opened in the recruiter's browser PDF viewer; a flaw in
  that viewer is outside CVere's control.
- **Rate limiting** covers logins only; the public application form and the status-link
  endpoints have no per-IP limit, so a flood has to be stopped at the reverse proxy.
- **Status links are bearer tokens.** Whoever has the link acts as the candidate. They are long
  and random, a new message invalidates the old link, and `Referrer-Policy` keeps them out of
  other sites' logs, but a forwarded email still exposes one.
- **Data at rest.** Files and the database are not encrypted by the application; that is left to
  the disk or the database server.
- **HSTS** is sent whenever the host is not localhost, including a plain http deployment on a LAN
  name, where browsers ignore it; it only protects once the site is served over https.
- **Dependency audits** find published advisories only; a dependency with an undisclosed flaw
  passes them.
