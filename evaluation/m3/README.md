# M3: CV parsing and link extraction

This harness measures the profile the parser builds from a PDF: contact fields, the sections
beyond education and experience, links and their kinds, and the identifiers that link a
certificate or publication to a page.

```text
evaluation/m3/
  make_parse_set.py   generates the labelled PDFs and labels.json
  metrics.py          pure scoring functions, no model or database
  run_parse_eval.py   parses every CV, scores it, writes metrics.json and metrics.md
```

## Build and run

```powershell
python -m evaluation.m3.make_parse_set                    # data/eval/parse
python -m evaluation.m3.run_parse_eval --out data/eval/m3_run
```

`--data` points at another labelled folder, `--only` runs named cases, `--no-cache` skips the
model answer cache, and `--model` overrides `LLM_MODEL`. The runner goes straight through
`agents/parsing`, so only Ollama is needed, not the API or a database. One JSON per CV records
the profile, the quality record, warnings, dropped fields, pages, columns, model calls, cache
hits and seconds. `metrics.md` is the human report.

## The labelled set

`make_parse_set.py` invents ten CVs; no real person is described. Each label is the value a
perfect parser should return. The cases cover the layouts that break naive parsing:

| Case | What it tests |
|---|---|
| `standard` | Every section on one page, links and a credential identifier |
| `two_page` | Experience and skills continuing onto page 2, page provenance |
| `two_column` | A skills sidebar beside the main column, reading order |
| `inline_headings` | `Education: BSc ...` on the heading line |
| `no_headings` | A CV with no section headings at all |
| `link_heavy` | Labelled and bare links, a project link repeated in its text |
| `publications` | Title on one line, venue and year on the next |
| `certifications` | Two certificates, issuer lines and credential identifiers |
| `skills_matrix` | Category lines (`Languages:`, `Frameworks:`) and separate languages |
| `minimal` | Only a name and an email |

`labels.json` is keyed by file stem. Each label has the same shape as a parsed profile
(`name`, `email`, `phone`, `location`, `headline`, `summary`, `education`, `experience`,
`projects`, `skills`, `publications`, `certifications`, `awards`, `languages`, `interests`,
`links`) plus `identifiers`, the credential and publication URLs the parser should find.
Fields the CV does not state are `null` or empty and are skipped by the metrics rather than
counted as errors.

## Metrics

| Metric | Definition | Target |
|---|---|---|
| Contact accuracy | Exact, case and space insensitive match per labelled contact field | 0.95 |
| Entry recall / precision / F1 | An entry matches when any identifying key matches (`institution` or `degree`, `title` or `organization`, `name`, `title`) | F1 0.80 |
| Skill recall / precision / F1 | Set overlap over the labelled skills | reported |
| Link recall / precision / F1 | URLs matched after normalisation (`dedupe_key` strips the scheme, `www.`, a trailing slash and tracking parameters) | 0.90 both |
| Link kind accuracy | The share of matched links whose kind is right | reported |
| Identifier recall | Credential and publication URLs found among the links | 0.90 |

A metric that a case does not exercise (for example link precision on `minimal`) is left out
of the macro average instead of being counted as a zero. A CV that cannot be parsed at all is
reported as failed and left out of the profile averages; the failure count is always shown.

## Results

A run with the model pointed at a dead port exercises the rule-based fallback (the path the
pipeline uses when Ollama is down). On the ten cases above it met every target:

| Metric | Value |
|---|---|
| Contact accuracy | 1.00 |
| Link recall / precision / kind accuracy | 1.00 / 1.00 / 1.00 |
| Entry F1 (mean) | 1.00 |
| Identifier recall | 1.00 |
| Skills F1 | 1.00 |
| Fallback parses | 10 / 10 |

These figures are optimistic on purpose: the set is synthetic and the labels were written
from the same conventions the parser follows. They show that extraction, section grouping,
link reconciliation and the fallback work end to end. The model-assisted path is measured by
running the same command against a live `qwen2.5:3b`; the quality record in each JSON reports
which path ran, the chunks read, the fields the grounding check removed and any warnings.

`backend/tests/test_parse_eval.py` unit tests every metric function and the generated set, so
the harness cannot silently drift from the report format.
