# Agents

| Folder | Module | Purpose |
|---|---|---|
| `rubric/` | M2 | Generate the evaluation dimensions for each job |
| `assessment/` | M4 | Extract claims, blind them, score each CV section against the rubric with citations (holistic, checklist or hybrid mode), aggregate per dimension |
| `ranking/` | M6 | Rank a job's assessed candidates with uncertainty bands, tiers, tie groups, weight sensitivity, explanations and a suggested shortlist (pure functions) |
| `interview/` | M7 | Prepare a tailored interview kit per candidate and stage from the assessment's gaps and unchecked claims (blinded input, protected-term lint, template fallback) |
| `verification/` | M5 | Check claims against the public sources a candidate provided (GitHub, links, certificate pages, Crossref, arXiv), merge the results with the CV-only verdicts |

Agents never call each other. They read and write the shared records in `backend/app/models.py`.
