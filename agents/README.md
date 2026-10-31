# Agents

| Folder | Module | Purpose |
|---|---|---|
| `rubric/` | M2 | Generate the evaluation dimensions for each job |
| `sections/` | M4 | Score each CV section against the rubric, with citations |
| `verification/` | M5 | Check claims against the work a candidate links to (spring) |

Agents never call each other. They read and write the shared records in `backend/app/models.py`.
