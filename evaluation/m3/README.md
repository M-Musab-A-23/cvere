# M3: CV parsing and link extraction

This harness measures the profile the parser builds from a PDF: contact fields, the sections
beyond education and experience, links and their kinds, and the identifiers that link a
certificate or publication to a page.

```text
evaluation/m3/
  make_parse_set.py   generates the labelled PDFs and labels.json
  make_stress_set.py  generates 15 harder layouts (data/eval/m3_stress)
  consented.py        prepares and checks the real-CV set (data/eval/m3_consented)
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

## The stress set

`make_stress_set.py` builds 15 harder CVs, again invented, from the layouts real applicants
send and the earlier parser got wrong: a right-hand name beside a dark sidebar, an education
table with no separators, `MM/YYYY`, `Sept'14` and `Summer 2018` dates, Urdu mixed with English,
Unicode bullets and check marks, one-line `Role at Employer (dates)` entries, numbered
publications with author lists, certificates with levels and `issued` lines, a career break,
dates written before each entry with a stated break between jobs, a four-page senior CV and a CV with no links at all.

```powershell
python -m evaluation.m3.make_stress_set                  # data/eval/m3_stress
python -m evaluation.m3.run_parse_eval --data data/eval/m3_stress --out data/eval/m3_stress_run
```

Rule-based fallback (model unreachable), before and after the layout and entry work:

| Metric | Before | After |
|---|---|---|
| Contact accuracy | 0.75 | 1.00 |
| Location accuracy | 0.07 | 1.00 |
| Entry F1 (mean) | 0.53 | 1.00 |
| Link precision / kind accuracy | 0.95 / 0.85 | 1.00 / 1.00 |

With the model (`qwen2.5:3b` on CPU) the same 14 CVs score 1.00 on every metric. 13 were
structured by the model and reconciled with the rules; one (`academic_lecturer`) hit the
model timeout after about three minutes and fell back to the rules, still scoring 1.00. The
mean is about 106 seconds per CV on this machine, almost all of it model time.

After the security and coverage work (render-and-diff check, reworded-injection check, Urdu and
right-to-left order, career breaks, the year-first case), the rule-based fallback still scores
1.00 on every metric on all 15 stress CVs and the ten base CVs, the pixel check marks no word of
either set as hidden, and a parse takes about 2.5 seconds per CV without the model.

The ten-case set above still scores 1.00 on every metric after the change, so the new rules
did not trade one layout for another. Both sets are synthetic and were written alongside the
parser, so these are regression results, not an estimate of accuracy on real CVs; a labelled
sample of real, consented CVs is the next measurement to make.

## The consented set (real CVs)

Both sets above are synthetic and were written alongside the parser, so they are regression
tests. The proposal's accuracy estimate needs 20 to 50 real CVs, given with consent and labelled
by hand. `consented.py` prepares that set and refuses to score it until it is in order; scoring
is the usual runner.

```powershell
python -m evaluation.m3.consented init     --data data/eval/m3_consented
python -m evaluation.m3.consented prelabel --data data/eval/m3_consented
python -m evaluation.m3.consented check    --data data/eval/m3_consented
python -m evaluation.m3.run_parse_eval --data data/eval/m3_consented --out data/eval/m3_consented_run
```

Protocol:

1. **Consent.** Each volunteer signs the consent form (what the CV is used for, that it stays on
   the project laptop, that they can withdraw). Record it in `consent.csv` as
   `slug,consent_date,withdrawn`. The CV file is renamed to its slug (`cv01.pdf`, `cv02.docx`);
   no file name, label or report contains the person's name.
2. **Storage.** The folder is under `data/`, which git ignores. Real CVs and their labels never
   enter the repository, a report or a screenshot. Withdrawal (`withdrawn` = `yes`) means
   deleting the file and its label; `check` lists any that remain.
3. **Labelling.** `prelabel` writes the parser's own reading to `labels.draft.json` to save
   typing. A draft anchors the reviewer on what the parser found, so each case is corrected
   field by field against the CV itself, `reviewed_by` is set, and only then is it moved into
   `labels.json`. `check` refuses unreviewed labels.
4. **Agreement.** A second person labels at least a fifth of the CVs from a blank form, not from
   the draft. `check --agreement second/labels.json` reports how often the two agree, with the
   same metrics the parser is scored on. Report it beside the results; fields where people
   disagree are not a fair test of the parser.
5. **Results.** Report the same table as the synthetic sets, with the number of CVs, the share
   that were scanned or Word files, and the agreement figure. Do not tune the parser on this set
   and then report it; keep a few CVs aside if rules are changed after the first run.
