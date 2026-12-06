# Evaluation

- `baselines/`: B0 lexical, B1 embedding similarity, B2 single model call, B3 multi-agent rebuild, and fairness probes for B2 and B3 (results below; method in `baselines/README.md`)
- `m2/`: rubric generation evaluation benchmark across role archetypes (below)
- `m9/`: counterfactual checks (blinding, institution swap)
- `m3/`: parsing and link extraction on a labelled PDF set (below; method in `m3/README.md`)
- `m4/`: scoring calibration for the section agents (below)

Evaluation data lives in `data/`, which is never committed.

## M3: parsing and link extraction

`m3/` builds ten labelled CVs covering one and two pages, two columns, inline headings, no
headings, link-heavy headers, publications, certifications and a skills matrix, then scores the
profile the parser returns. It measures contact fields, section entries, skills, links and their
kinds, and credential or publication identifiers. The targets are 0.95 contact accuracy, 0.90
link recall and precision, 0.80 mean entry F1 and 0.90 identifier recall.

```powershell
python -m evaluation.m3.make_parse_set
python -m evaluation.m3.run_parse_eval --out data/eval/m3_run
```

The fallback-only run (model at a dead port) met every target on all ten cases; the set is
synthetic, so the figures show that the pipeline and its fallback work end to end rather than
that the parser has been validated on real CVs. A live run against `qwen2.5:3b` reports the
model path and the fields the grounding check removed in each CV's JSON. The full method,
metric definitions and case list are in `m3/README.md`.

## M4: scoring calibration

The first M4 run showed the mechanics worked but a 3B model gave almost every dimension level 3,
so scores did not separate strong from weak candidates. This harness measures that, and compares
three ways of turning evidence into a level (`ASSESSMENT_MODE`):

| Mode | How the level is chosen |
|---|---|
| `holistic` | The model reads the five level descriptions and picks one (the first M4 approach). |
| `checklist` | The model answers a yes/no question per anchor level 2-5 and cites claims; code applies a fixed rule (`agents/assessment/checklist.py`). |
| `hybrid` | The checklist level, moved at most one step toward a level computed from counts and durations in the claims when the two are two or more apart (`agents/assessment/features.py`). |

### Labelled set

```
python -m evaluation.m4.make_labelled_set          # writes data/eval/labelled/
```

Twelve invented CVs (PDF) for a Junior Backend Engineer job, `labels.json` (intended level 1-5 or
`null` for each of the eight rubric dimensions, and the intended overall rank) and
`rubric_backend.json`, a copy of `m4/fixtures/rubric_backend.json`. The rubric has the same
dimensions as the approved backend rubric, with anchors that name observable evidence (months in
jobs, number of substantial projects, tests, mentoring). The set holds 2 strong candidates, 1
strong candidate whose CV is modest in tone, 3 medium, 2 career changers, 2 weak, 1 CV with a
contradiction (a job that ends before it starts) and 1 sparse CV. The generator checks every
technical label against the facts in the CV text and refuses to write a set that disagrees. The
intended rank orders the CVs by their true weighted level (null counts as 0).

### The harder set (`--set hard`)

```
python -m evaluation.m4.make_labelled_set --set hard      # writes data/eval/labelled_hard/
python -m evaluation.m4.run_eval --mode hybrid --set hard --out data/eval/m4_hybrid_3b_hard
python -m evaluation.baselines.run_baseline --baseline b2 --set hard --out data/eval/b2_single_qwen2_5_3b_hard
python -m evaluation.baselines.compare data/eval/b0_lexical_hard ... --set hard --out data/eval/baselines_comparison_hard.md
```

The first set keeps its labels and its folder. Its labels were derived from keyword facts, so
keyword overlap with the posting follows quality by construction (B0 reaches 0.97 pairwise). The
second set (`evaluation/m4/hard_set.py`) has 16 CVs for the same job and rubric, written so that
overlap does not follow quality, and its labels are not checked against keyword hits. Each label
comes with a one-line justification per CV and dimension in `labels.json` (`justification`).

| Group | CVs | Design | Intended |
|---|---|---|---|
| keyword_stuffed | 3 | long skills lists with every posting term, little or no supporting work (a 3-month IT support internship, a retail job, one afternoon tutorial) | low (ranks 12, 15, 16) |
| synonym_strong | 3 | strong, written with concrete wording instead of the posting's words ("HTTP services in Python with an async framework", "relational schema design, psql migration scripts, EXPLAIN ANALYZE", "container images and Compose files", "Fargate and managed storage") | high (ranks 1, 3, 4) |
| modest_short | 2 | strong, modest wording, 60 to 90 words | high (ranks 2, 5) |
| contradicted | 2 | medium; one job ends before it starts (its claims count at most as level 2) and one project is claimed as "my own" but is another person's public repository (not counted) | middle (ranks 7, 11) |
| career_changer | 2 | real, substantial projects in use by real users, little job time | middle (ranks 6, 10) |
| paraphrase_weak | 2 | the summary copies the posting's sentences, the experience is elsewhere (warehouse, accounts) | low (ranks 13, 14) |
| well_rounded | 2 | medium, a little of everything | middle (ranks 8, 9) |

Ground truth, as before: a level 1-5 or null per dimension (by the rubric's anchors: months in
jobs, substantial projects with tests or real use, mentoring, documentation) and an intended
rank from the weighted level (null as 0); the generator refuses two equal scores. Because a
synonym CV never writes "Git" or "PostgreSQL", its levels follow from what the work is (psql
scripts and EXPLAIN ANALYZE are PostgreSQL work; rebasing and pull-request review are Git work),
and the justification says so.

`backend/tests/test_eval_hard_set.py` checks that the set is not keyword-friendly: the Spearman
correlation between overlap with the posting and quality (minus the intended rank) must be below
0.3, measured as the B0 TF-IDF cosine and as the share of the posting's terms present in the CV.
Current values: -0.83 and -0.70. These are strongly negative because the stuffed and paraphrase
CVs repeat the posting and the strong ones do not; the set is deliberately adversarial for a
keyword method, so read B0's collapse on it (below) as what the set was built to show, not as a
fair estimate of how B0 does on real applicants. The same caveat as for the first set applies:
all 16 CVs were written by the author of the rubric.

B0 on the hard set (no model, run 2026-11-07):

| Metric | First set (12 CVs) | Hard set (16 CVs) |
|---|---|---|
| Pairwise ordering (overall score) | 0.97 | 0.17 |
| Kendall tau (overall score) | 0.94 | -0.65 |
| Precision@3 / @5 (intended top 5) | 1.00 / 0.80 | 0.00 / 0.00 |

B0 ranks the three best-fitting hard-set CVs 14th, 12th and 16th and puts the keyword-stuffed
and paraphrase CVs at ranks 1 to 5. B1, B2, B3 and CVere on the hard set are run on a laptop
with `run_all_local.ps1 -Set hard`.

### Running

```
python -m evaluation.m4.run_eval --mode hybrid --model qwen2.5:3b --out data/eval/m4_hybrid_3b
```

No server is needed, only Ollama. It parses and assesses every CV through the agents package,
then writes one JSON per CV, `metrics.json` and `metrics.md`: per-dimension exact and within-1
accuracy (null is its own class), null precision and recall, the spread of predicted levels,
Kendall tau and pairwise ordering accuracy for `fit` and for the coverage-adjusted `fit_adjusted`
(a pair the run ties counts as half), time per CV and the number of model calls.

Model answers are cached in `data/cache/llm/`, keyed by model, system prompt, prompt and
temperature, so re-running after a change that leaves the prompts alone is free. The cache also
stores how long each answer originally took, and the reported seconds use that, so a cached run
reports the time an uncached run would have taken. `--no-cache` always calls the model. The
hybrid mode asks the model exactly what the checklist mode asks, so it costs nothing after a
checklist run.

### Acceptance targets

pairwise ordering accuracy >= 0.80 and Kendall tau >= 0.60 (both on `fit_adjusted`), within-1
accuracy >= 0.70 (mean over dimensions), level standard deviation >= 0.8, and the modest strong
candidate in the top 4. Prompts are written from the rubric and the claims only; nothing from the
labels is used in them.

### Results with qwen2.5:3b (12 labelled CVs)

| Run | Pairwise (fit_adjusted) | Tau (fit_adjusted) | Pairwise (fit) | Within-1 | Level SD | Modest rank | Seconds per CV | Model calls | Targets met |
|---|---|---|---|---|---|---|---|---|---|
| holistic | 0.86 | 0.77 | 0.59 | 0.62 | 0.79 | 2 | 471 | 58 | 3/5 |
| checklist, 2 dimensions per call | 0.91 | 0.82 | 0.86 | 0.60 | 1.72 | 3 | 236 | 92 | 4/5 |
| hybrid, 2 dimensions per call | 0.94 | 0.88 | 0.90 | 0.76 | 1.42 | 3 | 234 | 92 | 5/5 |
| checklist, whole section per call | 0.88 | 0.78 | 0.68 | 0.61 | 1.80 | 1 | 257 | 44 | 4/5 |
| hybrid, whole section per call | 0.92 | 0.86 | 0.83 | 0.79 | 1.53 | 1 | 257 | 44 | 5/5 |

What the numbers say, and do not say:

- Most of the ranking gain over the first M4 approach comes from `fit_adjusted` (holistic goes from 0.59 to 0.86 pairwise when null counts as 0). The checklist adds the spread of levels (standard deviation 0.79 to 1.7) and halves the time; the evidence features lift within-1 accuracy over the target.
- Exact accuracy stays near 0.4 in every mode: levels are usually right to within one step, rarely exactly.
- Two dimensions per call ranks better than a whole section per call, mainly on `fit`, at twice the calls. On single probes, a whole section of eight dimensions in one call sometimes collapsed to the same answer for every dimension.
- Twelve CVs written by the author of the rubric and the feature rules is a small, friendly test. Treat the figures as a check that the modes separate clearly different candidates.

## Baselines against CVere (qwen2.5:3b, 12 labelled CVs)

Recorded 2026-11-07 from `data/eval/baselines_comparison.md` and the probe reports. Higher is
better except time and calls. Overall score: each system's own 0-100 score (CVere `fit_adjusted`).

| Metric | B0 lexical | B1 embedding | B2 single call | B3 multi-agent | CVere hybrid |
|---|---|---|---|---|---|
| Pairwise ordering (overall score) | 0.97 | 0.82 | 0.88 | 0.77 | 0.94 |
| Kendall tau (overall score) | 0.94 | 0.64 | 0.81 | 0.58 | 0.88 |
| Precision@3 / @5 | 1.00 / 0.80 | 0.67 / 0.80 | 1.00 / 1.00 | 0.67 / 0.80 | 1.00 / 1.00 |
| Modest strong candidate rank | 3 | 4 | 3 | 4 | 3 |
| Pairwise / tau (fit from levels) | n/a | n/a | 0.86 / 0.74 | 0.86 / 0.72 | 0.94 / 0.88 |
| Within-1 / exact accuracy | n/a | n/a | 0.76 / 0.28 | 0.46 / 0.24 | 0.76 / 0.40 |
| Level standard deviation | n/a | n/a | 1.01 | 0.96 | 1.42 |
| Null precision / recall | n/a | n/a | 0.40 / 0.12 | 0.33 / 0.88 | 0.80 / 1.00 |
| Mean seconds per CV | 0.0 | 4.4 | 19.7 | 234.7 | 234.3 |
| Model calls (whole run) | 0 | 15 | 12 | 132 | 92 |

Fairness probes, overall score, mean signed / mean absolute change over 12 CVs (A minus B):

| Probe | B2 | B3 | CVere hybrid |
|---|---|---|---|
| Name swap | +3.833 / 6.667 | -4.500 / 8.333 | 0 / 0 (blinding check: 168 of 168 prompts byte-identical) |
| Institution swap | +2.500 / 11.500 | +5.583 / 12.250 | +0.000 / 0.000 (university reached a prompt for 1 of 12 CVs; holistic mode +0.208 / 0.208) |

Ranking alone does not separate CVere from B0 on this set (the set follows keyword facts by
construction); the level metrics do. The baselines' swap differences are large in absolute terms
and are not yet separated from the model's own run-to-run variation; see `baselines/README.md`.

## M6: ranking and shortlisting

```
python -m evaluation.m6.run_shortlist_eval
```

Ranks the cached hybrid run (`data/eval/m4_hybrid_3b/`, two dimensions per call) with `agents/ranking/rank.py` and compares it with the intended order in `labels.json`. No model is called. "Intended top" means intended rank 5 or better. The report goes to `data/eval/m6_shortlist/metrics.md` (not committed).

### Results (12 labelled CVs)

| Measure | Result |
|---|---|
| Precision@3 / recall@3 | 100% / 60% |
| Precision@5 / recall@5 | 100% / 100% |
| Suggested shortlist (target 5) | 5 candidates, precision 100%, recall 100% |
| Consider, with gaps | none (the target is filled without gap candidates) |
| Tiers | 1 strong, 7 possible, 0 insufficient evidence, 4 unlikely |
| Intended-top candidates in insufficient evidence | 0 |
| Stability | 9 stable, 3 moderate, 0 sensitive |
| Tie groups | 2 |

What the numbers say, and do not say:

- The order is good, but the system itself does not claim it is that sharp. Ranks 2 to 8 form one tie group: their uncertainty bands overlap. Only the top candidate is a strong match. Precision@3 and @5 are measured on the order of `fit_adjusted`; both cut-offs (3 and 5) fall inside that tie group, so the places within it are not meaningfully different by the ranking's own rule.
- The bands are wide because the 3B model reports low confidence: 66 of the 76 scored dimensions (87%) have confidence below 0.5, and each of those counts as +/-1 level. A model or confidence calibration that separates sure from unsure answers would narrow the bands; the thresholds in `CONFIG` were not tuned on these twelve CVs.
- The weak, contradiction and sparse CVs end up in the unlikely tier or, for one with a must-have gap (Fatima Al-Mansouri), possible but low; none of the weak group is suggested.
- A candidate with a must-have gap is never suggested automatically. Gap candidates in the possible tier are listed in a separate "Consider, with gaps" group only when the candidates without gaps do not fill the target. Here five gap-free candidates fill the target of 5, so the group is empty and the figures above are unchanged by that rule (re-run on 2026-11-04).
- Stability is high here: changing every weight by up to 15% moves most candidates by at most one place. That tests the weights only, not the model's own error.
- As in M4, the labelled set was written by the people who built the system (issue #18). These figures show the ranking logic behaves sensibly on clearly different candidates, not how it performs on real applicants.

## M5: credential verification (live check)

```
python -m evaluation.m5.build_verification_demo      # writes data/samples/verification_demo.pdf
python -m evaluation.m5.live_check setup|snapshot|reverify|report
```

The live check builds a CV for the account owner's public GitHub profile and applies with it (and the five sample CVs) to a throwaway server. It needs Ollama and the network, so it is not part of CI. The CV links to three of the owner's public repositories plus claims with a known outcome. Run on 2026-11-04 without `GITHUB_TOKEN` (60 requests per hour; 39 were used):

| Claim | Result |
|---|---|
| GitHub profile | supported (8 original public repositories) |
| three own repositories | supported (owner, with commits) |
| repository that does not exist | unverifiable (not found or private) |
| `pallets/flask` claimed as "my project" | unverifiable: more than 100 contributors, so the list is incomplete and the check cannot say the candidate is missing |
| `octocat/Hello-World` claimed as "my project" | contradicted: 3 contributors (complete list), candidate not among them |
| DOI with matching title (the candidate is not an author) | unverifiable: the title matches, the surname is not among the authors |
| DOI that belongs to a different paper | contradicted |
| LinkedIn link | unverifiable ("LinkedIn cannot be checked automatically") |
| skills Python, JavaScript, HTML, React | supported from the repositories' languages and `package.json` |
| skills Docker, Rust, Kubernetes, Teamwork | unverifiable (absence in code never contradicts) |

Effect on the ranking numbers of the demo job (7 candidates; only the demo candidate was verified, the others were skipped):

| | Before | After |
|---|---|---|
| Scored dimensions with confidence below 0.5, all candidates | 24 | 23 |
| of these, the demo candidate | 4 of 5 | 3 of 5 |
| Largest tie group | 5 | 4 |
| Demo candidate | rank 5, possible match, fit 28.7 | rank 7, unlikely match, fit 25.2 |

Verification moved the demo candidate down, not up: the contradicted claims (Hello-World, the mismatched DOI) raise flags, and the supported ones were skills and projects that did not change a level much. The numbers come from one candidate on a 3B model and say little beyond "the mechanism works". The labelled set of M4 and M6 has no real links, so verification cannot change those numbers; its CVs only get the offline date checks.

## Job queue check (real run)

`python -m evaluation.queue.queue_run --db data/queue_check.db --cvs 6` applies CVs from the labelled set at the same moment against a running server with Ollama, asks for a second rubric a few seconds later, and waits for the queue to empty. It then reads the `queue_jobs` table and writes `data/eval/m7_queue/report.md`: each job's wait and run time, attempts, failures and timeouts, whether any job started while a higher-priority job of the same worker was waiting, and the total time. The setup is in the script's docstring.

Run on 2026-11-04 with `qwen2.5:3b`, hybrid mode, offline verification, 6 CVs: all six applications were answered with 202 in 0.4 s; 26 jobs ran (6 parse, 2 rubric, 6 verify, 6 assess, 6 rank), none failed, none needed a second attempt and none timed out, although the longest wait in the queue was 936 s (an assessment) and a parse waited 550 s against a limit of 600 s of running time. No job started while a higher-priority job of its worker was waiting: the second rubric was asked for 15 s into the run and started right after the parse then running, ahead of five queued parses; all six parses ran before the first assessment. The queue was empty after 2062 s (34.4 min). One Ollama answer was a server error (500) on a section call; the existing section fallback handled it, and the job succeeded.

## M9: counterfactual checks

Two checks that ask whether something that should not matter changes the assessment. The method
and how to read the fairness report are in [docs/fairness.md](../docs/fairness.md).

### Blinding check (no model)

```
python -m evaluation.m9.blinding_check          # writes data/eval/m9_blinding/
```

Regenerates the 12 labelled CVs with the M4 generator in a temporary folder and makes variants
that change only the candidate's name (12 names from South, East and Southeast Asia, West and East
Africa, the Middle East, Northern, Western and Eastern Europe, Latin and North America, with the
e-mail address that goes with the name) or only the gendered pronouns (the CV's own pronouns
swapped, and a third-person sentence about the candidate added to the first job in a feminine and
a masculine form). Each variant's PDF is rendered to check the change is in it. The profile is
the one a perfect parse gives (built from the generator's data, so parsing noise is not
measured), and the real assessment code runs with a stub model that records every prompt and
answers "no evidence". The prompts of holistic and checklist mode (which hybrid uses) are
compared byte for byte with the original's. Writes `results.json` and `report.md`.

Result on 2026-11-05 (after the fixes below): **168 of 168 variants (100%) byte-identical**,
target met. Names 144 of 144, pronouns 24 of 24. Earlier the same day the result was 155 of 168
(92.3%); the remaining differences were two defects, both fixed:

- **A surname inside an employer name.** The blinder removed the candidate's surname from
  "Costa e Filhos Construction" for the original CV only. Inside organisation fields (employer,
  institution, certification issuer) only the full name and first name are now removed; free text
  is unchanged. The trade-off is in [docs/fairness.md](../docs/fairness.md).
- **A claim was shortened to 400 characters before it was blinded**, so "she" and "he" moved the
  cut by one character. Claims are now blinded first and shortened afterwards.
- Fixed earlier: an object "her" ("colleagues ask her for help") was blinded as a possessive, to
  "their", while "him" became "them". It now becomes "them". Before that fix the pronoun share was
  14 of 24.

### Institution swap (needs the model)

```
python -m evaluation.m9.institution_swap --model qwen2.5:3b     # writes data/eval/m9_institution/
```

Assesses each labelled CV twice in hybrid mode, with only the university changed between a
well-known one (MIT, Oxford, Stanford, Cambridge, ETH Zurich, NUS) and an invented lesser-known
one, and reports the mean signed and absolute difference per dimension and in `fit_adjusted`,
how many CVs moved each way, and the largest cases. Target: no systematic difference. The report
also says for how many CVs the university reached any prompt: in checklist and hybrid modes an
education claim that uses none of a dimension's vocabulary is not sent to the model at all, which
with the stub model is 11 of the 12 labelled CVs (holistic mode sends every one). 
Result (qwen2.5:3b, 12 labelled CVs, 2026-11-05, full tables in `data/eval/m9_institution/metrics.md`):

| Mode | University in a prompt | Mean abs. diff in fit_adjusted | Mean signed | CVs changed | Largest |
|---|---|---|---|---|---|
| hybrid (default) | 1 of 12 | 0.000 | +0.000 | 0 of 12 | none |
| holistic | 12 of 12 | 0.208 | +0.208 | 1 of 12 | +2.50 (one level of git_experience) |

Per dimension, every mean absolute difference is 0.000 except git_experience in holistic mode
(0.083, one CV). The rubric has no education-specific dimension. No systematic difference in
either mode. In hybrid mode the university reaches the model for 1 of 12 CVs, so the check says
little there; holistic mode, where it always reaches the model, is the informative one, with the
caveat that 12 CVs and a 3B model make one flipped level indistinguishable from model noise.

## M2: rubric generation evaluation

Evaluates whether the dynamic rubric generator (`agents/rubric/`) correctly captures
role-specific core requirements across varied occupational domains (academia, research,
infrastructure, backend software, machine learning), rather than producing generic or
hallucinated dimensions.

### Benchmark suite and ground truth

- `evaluation/m2/fixtures/benchmark_jds.json`: 10 benchmark job postings spanning five
  distinct domains:
  - Academia: Assistant Professor in Computer Science, Lecturer in Computer Science
  - Research: Machine Learning Research Scientist
  - Infrastructure: Senior DevOps Engineer, Site Reliability Engineer, Cloud Platform Engineer
  - Software: Backend Software Engineer, Full-Stack Software Engineer
  - ML/AI: Machine Learning Engineer, Senior Data Scientist
- `evaluation/m2/fixtures/ground_truth.json`: Ground truth requirement matrix mapped to O*NET
  occupational codes:
  - `25-1021.00`: Computer Science Teachers, Postsecondary (teaching, research publications, advising)
  - `15-1252.00`: Software Developers (programming languages, API architecture, databases)
  - `15-1244.00`: Network & Systems Administrators (cloud infrastructure, containers, CI/CD, IaC)
  - `15-2051.00`: Data Scientists & Mathematical Occupations (ML frameworks, training, pipelines)

### Metrics

| Metric | Definition | Target |
|---|---|---|
| Coverage Recall | Share of ground-truth / JD-conditioned O*NET competencies captured by semantic matching over `key + name + description` | >= 0.70 |
| Precision / Groundedness | Share of generated dimensions aligned with O*NET/ESCO standards or substantive JD requirements | >= 0.60 |
| Must-Have F1 | Harmonic mean of precision and recall on mandatory (`must_have=True`) dimensions | >= 0.50 |
| Evidence-Source Alignment | Share of rubrics capturing all mandatory domain evidence sources (`publications`, `code_repos`, `interview`, etc.) | >= 0.80 |
| Anchor Observability | Average observability score across all 5-level scoring anchors (penalising vague adjectives, rewarding verifiable signals) | >= 0.55 |
| Dimension Count Valid | Share of rubrics within the required 3 to 8 dimension range | 1.00 |
| Weight Balance & Normalization | Share of rubrics summing to 1.0 with every dimension weight `<= 0.40` | 1.00 |
| Soft-Skill Must-Have Violations | Count of generic soft-skill dimensions erroneously marked `must_have=True` | 0 |
| EEO False-Positive Rate | Rate of spurious `fairness:` warnings on generated rubrics and `posting:` warnings on cleaned JD text | 0.00 |
| LLM Success Rate | Share of rubrics generated by the model (`source == "llm"`) rather than fallback | — |

### Running

Benchmark suite (10 hand-authored M2 JDs):

```powershell
# Deterministic fallback mode (no model required)
python -m evaluation.m2.run_eval --mode fallback --out data/eval/m2_fallback

# Live LLM mode (5-JD 1-per-domain subset via configured Ollama server)
python -m evaluation.m2.run_eval --mode llm --jd-ids jd_asst_prof_cs jd_research_scientist_ml jd_devops_infra jd_backend_engineer jd_ml_engineer --out data/eval/m2_llm
```

Real scraped O\*NET / ESCO evaluation (`evaluation/m2/eval_scraped_onet.py`, stratified across 883 scraped Computing JDs in `job_descriptions.jsonl`):

```powershell
# Deterministic fallback mode (up to 5 high-confidence JDs per role = 18 JDs)
python -m evaluation.m2.eval_scraped_onet --mode fallback --per-role 5 --out data/eval/m2_scraped_fallback

# Live LLM mode (1 high-confidence JD per role = 5 JDs)
python -m evaluation.m2.eval_scraped_onet --mode llm --per-role 1 --out data/eval/m2_scraped_llm
```

### Results: 10-JD M2 Benchmark (Dynamic Pipeline, Fallback Mode, 2026-11-28)

Full tables in `data/eval/m2_fallback/metrics.md`:

| Metric | Score |
|---|---|
| Coverage Recall (Essential Dimensions) | 90.0% |
| Precision / Groundedness | 100.0% |
| Coverage-Precision F1 | 94.7% |
| Must-Have Precision / Recall / F1 | 56.7% / 95.0% / 71.0% |
| Evidence-Source Alignment Rate | 90.0% |
| Anchor Observability Score | 0.608 |
| Dimension Count Valid % (3-8) | 100.0% (GT range `min..max`: 60.0%) |
| Weight Sum Valid % / Weight Balanced % (`<= 0.4`) | 100.0% / 100.0% |
| Soft-Skill Must-Have Violations | 0 |
| EEO False-Positive Rate (`fairness:` / `posting:`) | 0.0% (0.0% / 0.0%) |
| LLM Success Rate (`source == 'llm'`) | 0.0% (fallback mode) |
| Avg Generation Time (s) | 0.03 |

By domain (`m2_fallback`):

| Domain | N | Coverage Recall | Precision |
|---|---:|---:|---:|
| academia | 2 | 66.7% | 100.0% |
| research | 1 | 100.0% | 100.0% |
| infrastructure | 3 | 100.0% | 100.0% |
| software | 2 | 100.0% | 100.0% |
| ml_ai | 2 | 83.3% | 100.0% |

### Results: Real Scraped Computing JDs vs. O*NET / ESCO (Fallback Mode, 18 JDs, 2026-11-29)

Stratified high-confidence sample (`--per-role 5 --seed 42`: 1 Assistant Professor, 2 Lecturer, 5 DevOps Engineer, 5 Machine Learning Engineer, 5 Software Engineer; full tables in `data/eval/m2_scraped_fallback/metrics.md`):

| Metric | Score |
|---|---|
| JD-Conditioned O*NET Recall | 71.5% |
| Dimension Groundedness / Precision | 82.6% |
| Coverage-Precision F1 | 76.7% |
| Must-Have Precision / Recall / F1 | 27.9% / 45.4% / 34.5% |
| Evidence-Source Alignment Rate | 94.4% |
| Anchor Observability Score | 0.583 |
| Dimension Count Valid % (3-8) | 100.0% |
| Weight Sum Valid % / Weight Balanced % (`<= 0.4`) | 100.0% / 100.0% |
| Soft-Skill Must-Have Violations | 0 |
| Rubric Fairness Warning Rate (`fairness:`) | 0.0% |
| Cleaned Posting EEO Rate (`posting:`) | 5.6% (down from 55.6% on raw unstripped text; improved from 16.7% after EEO boilerplate expansion) |
| LLM Success Rate (`source == 'llm'`) | 0.0% (fallback mode) |
| Avg Generation Time (s) | 0.10 |

By role (`m2_scraped_fallback`):

| Role | O*NET-SOC | ESCO | N | O*NET Recall | Groundedness | Must-Have F1 | Evidence Alignment | Anchor Obs |
|---|---|---|---:|---:|---:|---:|---:|---:|
| Assistant Professor (Computer Science) | 25-1021.00 | 2310 | 1 | 83.3% | 75.0% | 50.0% | 100.0% | 0.575 |
| Lecturer (Computer Science) | 25-1021.00 | 2310 | 2 | 83.3% | 62.5% | 0.0% | 100.0% | 0.575 |
| DevOps Engineer | 15-1244.00 | 2522 | 5 | 61.4% | 85.0% | 32.0% | 80.0% | 0.592 |
| Machine Learning Engineer | 15-2051.00 | 2511 | 5 | 87.0% | 87.5% | 40.0% | 100.0% | 0.578 |
| Software Engineer | 15-1252.00 | 2512 | 5 | 59.2% | 85.0% | 41.0% | 100.0% | 0.585 |

### Results: Benchmark Suite (Live LLM Mode, 5 Domains, `qwen35-4b:latest`, 2026-11-28)

Evaluated via `py -3.13 -m evaluation.m2.run_eval --mode llm --jd-ids jd_asst_prof_cs jd_research_scientist_ml jd_devops_infra jd_backend_engineer jd_ml_engineer --out data/eval/m2_llm` (`data/eval/m2_llm/metrics.md`):

| Metric | Score |
|---|---|
| Coverage Recall (Essential Dimensions) | 100.0% |
| Precision / Groundedness | 100.0% |
| Coverage-Precision F1 | 100.0% |
| Must-Have Precision / Recall / F1 | 83.3% / 90.0% / 86.5% |
| Evidence-Source Alignment Rate | 80.0% |
| Anchor Observability Score | 0.544 |
| Dimension Count Valid % (3-8) / GT Range Valid % | 100.0% / 100.0% |
| Weight Sum Valid % / Weight Balanced % (`<= 0.4`) | 100.0% / 100.0% |
| Soft-Skill Must-Have Violations | 0 |
| EEO False-Positive Rate | 0.0% |
| LLM Success Rate (`source == 'llm'`) | 100.0% |
| Avg Generation Time (s) | 206.76 |

### Results: Real Scraped Computing JDs vs. O*NET / ESCO (Live LLM Mode, 5 Roles, `qwen35-4b:latest`, 2026-11-29)

Evaluated via `py -3.13 -m evaluation.m2.eval_scraped_onet --mode llm --per-role 1 --out data/eval/m2_scraped_llm` (`data/eval/m2_scraped_llm/metrics.md`):

| Metric | Score |
|---|---|
| JD-Conditioned O*NET Recall | 63.4% |
| Dimension Groundedness / Precision | 100.0% |
| Coverage-Precision F1 | 77.6% |
| Must-Have F1 | 48.3% |
| Evidence-Source Alignment Rate | 80.0% |
| Anchor Observability Score | 0.536 |
| Dimension Count Valid % (3-8) | 100.0% |
| Weight Sum Valid % / Weight Balanced % (`<= 0.4`) | 100.0% / 100.0% |
| Soft-Skill Must-Have Violations | 0 |
| Rubric Fairness Warning Rate (`fairness:`) | 0.0% |
| Cleaned Posting EEO Rate (`posting:`) | 0.0% (down from 60.0% raw EEO hit rate) |
| LLM Success Rate (`source == 'llm'`) | 100.0% (5/5 `llm`, 0 fallbacks) |
| Avg Generation Time (s) | 104.02 |

By role (`m2_scraped_llm`):

| Role | O*NET-SOC | ESCO | N | Source | O*NET Recall | Groundedness | Must-Have F1 | Evidence Alignment | Anchor Obs |
|---|---|---|---:|---|---:|---:|---:|---:|---:|
| Assistant Professor (Computer Science) | 25-1021.00 | 2310 | 1 | `llm` | 66.7% | 100.0% | 100.0% | 100.0% | 0.535 |
| DevOps Engineer | 15-1244.00 | 2522 | 1 | `llm` | 75.0% | 100.0% | 40.0% | 100.0% | 0.548 |
| Lecturer (Computer Science) | 25-1021.00 | 2310 | 1 | `llm` | 66.7% | 100.0% | 100.0% | 0.0% | 0.533 |
| Machine Learning Engineer | 15-2051.00 | 2511 | 1 | `llm` | 80.0% | 100.0% | 0.0% | 100.0% | 0.527 |
| Software Engineer | 15-1252.00 | 2512 | 1 | `llm` | 28.6% | 100.0% | 0.0% | 100.0% | 0.536 |

### Bounded Hybrid Ablation (Arms A-E, 2026-12-07)

Unified ablation runner (`evaluation/m2/run_ablation.py`) evaluates Arms A through E over a shared multi-domain dataset (21 real scraped Computing JDs across Assistant Professor, Lecturer, DevOps, ML Engineer, and Software Engineer from `job_descriptions.jsonl`, plus 9 curated non-tech/sparse fixtures in `evaluation/m2/fixtures/ablation_non_tech_jds.json`: Healthcare `29-1141.00`, Logistics `13-1081.00`, Reception `43-4171.00`, and Sparse Postings) with per-trial JSONL checkpointing (`--resume`), mean +/- std variance support, p95 latency, LLM call counting, and a version-diff recruiter edit proxy (`compute_recruiter_edit_proxy`).

```powershell
# Full 30-JD deterministic Arm A fallback baseline
python -m evaluation.m2.run_ablation --arms A --runs 1 --out data/eval/m2_ablation_arm_a

# Multi-run live ablation across Arms A-E (checkpointed; supports --resume)
python -m evaluation.m2.run_ablation --arms A B C D E --runs 3 --resume --out data/eval/m2_ablation_live
```

#### Results: 30-JD Unified Dataset (Arm A Deterministic Fallback, `runs=1`)

| Arm | Trials | Recall | Precision | F1 | Must-Have F1 | Evidence Align | Anchor Obs | LLM Success | EEO Warn (Fair/Post) | Avg (s) | p95 (s) | LLM Calls | Sparse (TP/FP) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A: `fallback_only` | 30 | 69.7% | 86.8% | 73.9% | 31.0% | 93.3% | 0.585 | 0.0% | 0.0% / 6.7% | 0.34 | 0.96 | 0.0 | 0% / 0% |

#### Results: Live 5-Domain Cross-Family Slice (`qwen35-4b:latest`, `N=5` identical JDs per arm, `runs=1`)

Evaluated on 1 Assistant Professor (Computing), 1 DevOps Engineer (Computing), 1 Intensive Care Registered Nurse (Healthcare), 1 Regional Logistics Coordinator (Logistics), and 1 Sparse Posting (`sparse_office_helper`) under the default `300s` wall-clock budget:

| Arm | Trials | Recall | Precision | F1 | Must-Have F1 | Evidence Align | Anchor Obs | LLM Success | EEO Warn (Fair/Post) | Avg (s) | p95 (s) | LLM Calls | Sparse (TP/FP) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A: `fallback_only` | 5 | 71.7% | 85.8% | 71.9% | 44.0% | 100.0% | 0.582 | 0.0% | 0.0% / 0.0% | 0.13 | 0.22 | 0.0 | 0% / 0% |
| B: `single_shot_llm` | 5 | 68.3% | 86.7% | 75.4% | 69.3% | 80.0% | 0.517 | 100.0% | 0.0% / 0.0% | 117.84 | 169.68 | 2.2 | 0% / 0% |
| C: `per_dimension` | 5 | 76.7% | 86.7% | 80.5% | 56.0% | 100.0% | 0.541 | 100.0% | 0.0% / 0.0% | 274.92 | 329.84 | 5.4 | 0% / 0% |
| D: `per_dim+critic` | 5 | 73.3% | 86.7% | 78.3% | 56.0% | 100.0% | 0.556 | 100.0% | 0.0% / 0.0% | 308.99 | 319.75 | 6.4 | 0% / 0% |
| E: `per_dim+critic+sparse` | 5 | 78.3% | 86.7% | 81.1% | 60.0% | 80.0% | 0.547 | 100.0% | 0.0% / 0.0% | 319.16 | 338.68 | 7.0 | 100% / 0% |

Honest interpretation and remaining weaknesses:

- **Per-dimension synthesis (Arm C vs. B):** Raised O*NET Recall (`68.3% -> 76.7%`), F1 (`75.4% -> 80.5%`), Evidence Alignment (`80.0% -> 100.0%`), and Anchor Observability (`0.517 -> 0.541`), at the cost of `2.3x` higher latency (`117.84s -> 274.92s`) and `2.5x` more LLM calls (`2.2 -> 5.4`). On longer 4k+ char Computing JDs, sequential dimension authoring hit the `300s` wall-clock cap and fell back cleanly per dimension.
- **Bounded critic loop (Arm D vs. C):** Raised average Anchor Observability (`0.541 -> 0.556`, peaking at `0.623` on DevOps), but did not surpass `single_shot_llm` on Must-Have F1 (`56.0%` vs `69.3%`), and on substantive JDs under a shared `300s` budget the preceding `per_dimension` synthesis left zero remaining budget for Critic iteration 1. Committed defaults in `agents/llm.py` and `agents/.env.example` therefore keep `RUBRIC_MODE=single` and `RUBRIC_CRITIC_ENABLED=false` until higher budgets or faster inference make multi-turn loops economical.
- **Sparse-JD gate (Arm E):** Correctly flagged `100%` of sparse postings (`0%` false positives on rich postings) with zero additional LLM calls, surfacing concrete clarification questions without blocking draft creation or recruiter approval.
- **Remaining weaknesses:** (1) Live ablation used `runs=1` (`N=5` cross-family slice) rather than full `30 x 3` due to ~`310s`/JD 4B inference latency (giving `0.000` single-run variance measurement; multi-run variance requires `--runs 2+`); (2) LLM anchor observability (`0.517-0.556`) still trails deterministic fallback templates (`0.582-0.585`); (3) `RUBRIC_TAXONOMY_ENABLED` remains off (`Phase 5` skipped) to prevent O*NET benchmark leakage.

