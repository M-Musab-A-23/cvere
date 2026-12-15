# Privacy and data retention

This page describes what personal data CVere keeps about candidates, why, where, who can see it, how long it is kept and what candidates can do about it. It describes the software as built. It is not legal advice, and it does not claim that CVere, or any organisation using it, complies with any law; see [How this relates to data protection principles](#how-this-relates-to-data-protection-principles).

The code is in `backend/app/retention_service.py` (anonymisation, the sweep, the export and deletion) and `backend/app/routers/privacy.py` (the routes).

## What is collected and why

| Data | Where it comes from | Why it is needed |
|---|---|---|
| Name, email address | the apply form | to identify the application and to contact the candidate (the email also stops a second application to the same job) |
| Phone number, LinkedIn, GitHub and portfolio links | the apply form, optional | to contact the candidate; the links are checked as evidence of what the CV says |
| The CV (PDF, Word or image; an image is stored as a one page PDF without its metadata) | the apply form | the basis of the assessment |
| The text read from the CV (including any hidden or instruction-like text found in it, kept apart and flagged) and the parsed profile (education, experience, projects, skills, certifications, publications, links, career breaks) | parsing the CV with the self-hosted model | to turn the CV into claims that can be checked and scored |
| Claims and their verification results | the claims in the profile; checks of the public links the candidate gave and of a few public APIs (GitHub, Crossref, arXiv) | to tell recruiters which claims are supported; see "Credential verification" in the README |
| Assessment levels, confidence, fit, coverage, flags, the ranking | the section agents and the ranking | to support the people who shortlist; never a decision on its own |
| Interview bookings, kits, scorecards | recruiters, interviewers, the candidate's bookings | to run and record structured interviews |
| Decisions, offers, offer letters, feedback, review requests | staff and the candidate | to make, explain and review decisions |
| Internal notes | staff | team discussion of an application |
| Self-identification answers (gender, age band, disability, first-generation graduate) | the status page, voluntary, "Prefer not to say" by default | only to check, in aggregate, that the process treats groups alike ([fairness.md](fairness.md)) |
| Audit log | every action | accountability: who did what and when |
| Consent: given, when, which wording (`consent_version`) | the apply form | to show what the candidate agreed to |

Nothing is collected from anywhere else: CVere does not search for a candidate online, and fetches only the links the candidate gave.

## Where it is stored

- **Database** (`DATABASE_URL`: SQLite by default, PostgreSQL in deployment): everything above except the files. The self-ID answers are in their own table, `demographic_responses`, which no scoring code reads (`backend/tests/test_fairness_isolation.py`).
- **Files**: CVs in `data/uploads/` (`UPLOAD_DIR`), offer letters in `data/offers/` (`OFFER_DIR`), served only through protected routes. The verification HTTP cache (`data/cache/http/`) holds public pages fetched from the candidate's links for 24 hours. `data/` is never committed to git.
- **The model** is self-hosted (Ollama). No candidate data is sent to an outside AI service. Model answers are cached on disk only when the evaluation harness turns `LLM_CACHE` on; the server leaves it off.

## Who can see it

| | Candidate (status link) | Interviewer | Recruiter | Admin |
|---|---|---|---|---|
| Name, email, phone | own, in the export | no (a reference such as `CV-000012` instead) | yes (blinded by default in the ranking; showing names is recorded) | yes |
| CV file | own (they sent it) | no | yes (every view is recorded) | yes |
| Parsed profile, CV text | own, in the export | no | yes | yes |
| Claims and verification results | own, in the export | of the candidates they interview | yes | yes |
| Assessment levels, ranking | no | levels of the candidates they interview, not the ranking | yes | yes |
| Interview kit | no | the stages they sit on | yes | yes |
| Scorecards | no | their own; others' once theirs is submitted | submitted ones | submitted ones |
| Decisions, offers | the outcome, the offer and approved feedback | no | yes | yes, and approves offers |
| Internal notes | no | yes (they write them too) | yes | yes |
| Self-ID answers | own | no | no | aggregates only, groups under 10 hidden |
| Audit log | no | no | yes | yes |
| Data retention page | no | no | no | yes |

Interviewers see only the jobs they are assigned to, and of those only the candidates in the interview stages (`backend/app/access.py`). Every route declares who may use it, and `backend/tests/test_route_protection.py` checks the whole route table.

## Retention

`RETENTION_DAYS_AFTER_CLOSE` (default **180**) sets how long the personal data of candidates who were **not hired** is kept after the job closes. A job records when it was closed; jobs closed before this feature get the time of the migration.

- A daily queue job, `retention_sweep`, runs in the worker lane that never calls the model. It anonymises every application of a job closed more than the retention period ago, except hired candidates', and writes a summary to the audit log (`retention_sweep`, with the counts, the application and job ids and who ran it). Running it again removes nothing more.
- A **dry run** lists what would be removed and changes nothing: the admin page's preview (`GET /api/retention/preview`, not audited) or a queued dry run (`POST /api/retention/run` with `dry_run: true`, audited).
- **Hired candidates'** applications are kept until an admin archives them on the Data retention page, for example once the details are in the employment records. Archiving anonymises the application like the sweep does.
- **Admins** see the policy, the next sweep date, the preview, a Run now button, the hired candidates waiting to be archived and the history of sweeps at `/recruiter/retention`.
- **Candidates** see the retention period in plain language on their status page, with the removal date once the job has closed. The apply form's consent text says it too (consent version `v4`).

Why 180 days: long enough to answer a request for a human review, to handle a candidate who is reconsidered for the same role, and to produce the fairness report of a hiring round; short enough that CVs do not accumulate. It is a design default, not a legal requirement, and can be changed.

## Candidate rights

All through the status link, which is the credential. Each action is confirmed on the page and sent with `confirm: true`, and each is written to the audit log as the candidate's action.

- **Download my data** (`POST /api/public/applications/status/{token}/export`): a JSON file of everything stored about the application that the candidate may see. The structure:

  | Key | Contents |
  |---|---|
  | `format`, `version`, `generated_at`, `reference` | what the file is |
  | `application` | job title, when submitted, the status label, the consent (given, when, version) |
  | `submitted` | name, email, phone, the links from the form, and the stored CV file's size and SHA-256 |
  | `parsed_profile`, `cv_text` | the structured profile and the text read from the CV |
  | `claims` | each claim with its section, verdict and reason, and each check (verifier, verdict, reason, evidence links, when) |
  | `verification` | status, mode, when, counts |
  | `interviews` | stage, duration, status, start and end of each booking |
  | `decisions_shown_to_you` | the offer as shown (with any decline reason), the approved feedback, the review request with the candidate's message and the answer |
  | `self_identification` | the voluntary answers, if any |
  | `retention` | the retention notice from the status page |
  | `not_included` | what is left out and why (below) |

  Left out, with the reasons given in the file: the hiring team's internal notes (working notes, never used to score or sent to the model; the decision and what is shared with the candidate are included); other candidates (rankings and comparisons hold other people's data); interviewer identities and scores (so that interviewers can assess independently and candidly; the outcome and approved feedback are included); the internal assessment scores and the ranking (they compare the candidate with the criteria and other applicants and support the people deciding; the checks of the CV are included); the CV file itself (the candidate has it; its fingerprint shows which file is held).

- **Delete my application** (`POST /api/public/applications/status/{token}/delete`):
  - **before a final decision** (final means rejected, offered, hired or offer declined), the application is **withdrawn**: live interviews are cancelled, queued parsing, verification and assessment are cancelled, the stage becomes `withdrawn`, the job is ranked again without the candidate, and then the application is anonymised;
  - **after a final decision**, it is **anonymised** and the decision stays, without the candidate's details; an offer that is still open is declined first;
  - a **hired** candidate is asked to contact the team; an admin archives the application.

  The status link stops working afterwards, so the page shows the confirmation only and suggests downloading the data first.
- **Human review** of a decision, once one has been made (see the README, "Decisions, offers and feedback").
- **Self-ID answers** can be changed until a final decision and removed at any time.

## Anonymisation rules

The same rules apply whether the sweep, the candidate or an admin removes the data. Text is replaced with `[removed]`; files and the self-ID answers are deleted.

| Removed | Kept |
|---|---|
| CV file and offer letter files | the stage and the dates |
| name and email (a candidate with other applications under the same email keeps them; the anonymised one moves to a placeholder identity), phone, the form links | the assessment numbers: levels, confidence, fit, coverage, flag types |
| the parsed profile and the CV text | the claim ids, sections and verdicts |
| the text of each claim, its source reference and reason; verification evidence (links and excerpts) | the verifier and verdict of each check |
| score rationales and notes; interview kit questions and the claims they quote | the kit's dimensions and question purposes |
| scorecard notes and summaries | interview levels, recommendations and who gave them |
| the decision brief, open-issue details and notes in the decision packet | every decision's outcome, reason and who proposed and approved it; the packet's combined levels |
| the offer letter text and the offer link | the offer terms and status |
| the candidate's review message | the review's outcome and the staff answer |
| internal note text | who wrote a note and when |
| the self-ID answers | (they are not kept, so the candidate drops out of later fairness reports) |
| the status links of the application, its invitations and its offer | |
| candidate identifiers in audit entries: values under keys such as `path`, `url`, `email`, `message`, `text`, and any value containing the name, email, phone, a link or the account name in a link | the audit entries themselves, with staff names, emails and user ids as they were |

Approved feedback is kept: it is phrased from the rubric's anchors, and an item that names the candidate is replaced. Reasons written by staff are kept for accountability; a reason that names the candidate is replaced as a whole. Anonymisation is recorded on the application (`anonymised_at`, `anonymised_reason`: `retention`, `candidate` or `archived`) and in an `application_anonymised` audit entry.

## How this relates to data protection principles

CVere's design follows the principles below. Following a principle in the software is not the same as complying with a law: that depends on how an organisation deploys and operates it (its lawful basis, notices, contracts, security, records, backups and staff practice), and needs its own legal review.

**Pakistan's draft Personal Data Protection Bill.** Pakistan does not, at the time of writing, have an enacted general data protection law; the Ministry of IT and Telecommunication has published drafts of a Personal Data Protection Bill, whose text has changed between versions and may change again. The drafts set out principles that include notice, consent, disclosure, security, data integrity, retention (personal data not kept longer than its purpose needs) and access and correction for the data subject. CVere's notice and consent on the apply form, its limits on who sees what, the retention sweep and the export map onto those principles. Any reference to the bill should be checked against the version in force when CVere is deployed.

**GDPR principles** (Article 5 of the EU General Data Protection Regulation), used here as a widely known reference, not because CVere is necessarily subject to it:

- **Data minimisation**: the apply form asks for name, email and CV; phone and links are optional. Interviewers and the model's assessment and kit prompts get blinded data. Self-identification is voluntary, defaults to "Prefer not to say", stores only a category for self-description and is kept apart from scoring.
- **Purpose limitation**: application data is used to consider the candidate for the role they applied to; the self-ID answers only for aggregate fairness checks; internal notes are never sent to the model. Nothing is shared with outside services beyond the requests to the links the candidate gave.
- **Storage limitation**: personal data of unsuccessful candidates is removed a fixed time after the job closes, automatically, with a record of each sweep; what is kept afterwards no longer identifies the candidate.
- Related rights the software supports: access and a portable copy (the JSON export), erasure (Delete my application), and human involvement in decisions (people make every decision, and a candidate can ask for a review).

## Known limitations

- An application to a job that is never closed is never swept. Close jobs when hiring ends.
- The verification HTTP cache (`data/cache/http/`) is not cleared by the sweep; its entries are public pages, used for 24 hours, and should be cleared on a schedule in deployment. Database backups and server logs are outside CVere and need their own retention.
- A parse, verification or assessment that is already running when a candidate deletes their application may finish and write its result; later jobs of an anonymised application are cancelled.
- There is no self-service correction of submitted details; a candidate asks the team, or deletes and applies again.
- After anonymisation the candidate no longer counts in fairness reports, because their self-ID answers are deleted.
