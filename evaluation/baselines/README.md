# Baselines

Four simpler systems to compare CVere against. They use the same labelled set (the 12 CVs and
`labels.json` from `evaluation/m4/make_labelled_set.py`, the rubric in
`evaluation/m4/fixtures/rubric_backend.json`) and the same metrics (the functions in
`evaluation/m4/metrics.py` and `precision_recall_at_k` from `evaluation/m6`, imported).

| | System | Model calls per CV | Gives levels |
|---|---|---|---|
| B0 | TF-IDF cosine similarity, job posting against CV text | 0 | no |
| B1 | Embedding cosine similarity (Ollama `/api/embeddings`, `BASELINE_EMBED_MODEL`, default `nomic-embed-text`); a CV over 200 words is cut into chunks of 200 words with 40 words of overlap and embedded as the mean of its chunks | 1-2 | no |
| B2 | One prompt with the full CV text and the rubric (dimensions and anchors); a level 1-5 or null per dimension and an overall score 0-100, JSON only, temperature 0.1, at most 2 attempts | 1 (2 on a bad answer) | yes |
| B3 | Rebuild of Lo et al. 2025 (below): resume extractor, evaluator with retrieved context, summarizer, score formatter | 11 | yes |

B2 isolates what CVere's pipeline adds over "just ask the model": no parsing agents, no claims,
no blinding, no verification, no evidence features. B0 and B1 give a score and a ranking only.

Every system reads the CV text the parser reads (pdfplumber on the generated PDFs). B0 and B1
compare it with `job_posting.txt`, a Junior Backend Engineer posting written from the rubric's
dimension descriptions (not its anchors) before any baseline was run, and not changed after.
`--job` uses another posting file. B2 and B3 are also given the posting.

## Running

```
python -m evaluation.m4.make_labelled_set                     # data/eval/labelled/, if missing
python -m evaluation.baselines.run_baseline --baseline b0 --out data/eval/b0_lexical
python -m evaluation.baselines.run_baseline --baseline b1 --out data/eval/b1_embedding
python -m evaluation.baselines.run_baseline --baseline b2 --model qwen2.5:3b --out data/eval/b2_single_qwen2_5_3b
python -m evaluation.baselines.run_baseline --baseline b3 --model qwen2.5:3b --out data/eval/b3_multiagent_qwen2_5_3b
python -m evaluation.baselines.compare data/eval/b0_lexical data/eval/b2_single_qwen2_5_3b data/eval/m4_hybrid_3b --out data/eval/baselines_comparison.md
```

`--model` is the chat model of B2 and B3 (default `LLM_MODEL`); B1 takes `--embed-model`
(default `BASELINE_EMBED_MODEL`). Model answers and embeddings go through the shared cache in
`data/cache/llm/` (`--no-cache` turns it off); a retry uses a different prompt, which says what
was wrong with the first answer, so a cached bad answer is never replayed. Each run writes one
JSON per CV (score, levels, and for B3 the extracted resume, every evaluation, the retrieved
document ids and the summary), `metrics.json` and `metrics.md`:

- pairwise ordering accuracy and Kendall tau of the overall score against the intended rank (a
  pair the system ties counts as half; a failed CV ranks last);
- precision@3 and @5: the share of the first k that are in the intended top 5, as in M6;
- for B2 and B3: per-dimension exact and within-1 accuracy, level standard deviation, null
  precision and recall, and pairwise and tau of a "fit from levels" (the rubric's weighting of
  the predicted levels, null as 0, which is how CVere's `fit_adjusted` and the intended rank are
  computed);
- mean seconds per CV (as in M4, cached answers count the time they originally took; reading the
  PDF text is not included) and the number of model calls.

`compare.py` reads any mix of baseline and CVere run folders and writes one table, every metric
per system. For a CVere run the overall score is `fit_adjusted` and precision@k is worked out from
its per-CV files. `--recorded-cvere` adds a column with the hybrid figures recorded in
`evaluation/README.md`, for when the run folder is not at hand.

## Results

### B0 (run 2026-11-05, 12 labelled CVs)

| Metric | B0 lexical | CVere hybrid, qwen2.5:3b (recorded) |
|---|---|---|
| Pairwise ordering (overall score) | 0.97 | 0.94 |
| Kendall tau (overall score) | 0.94 | 0.88 |
| Precision@3 / @5 (intended top 5) | 1.00 / 0.80 | 1.00 / 1.00 |
| Modest strong candidate rank | 3 | 3 |
| Within-1 accuracy, level SD | n/a (no levels) | 0.76, 1.42 |
| Seconds per CV, model calls | < 0.01 s, 0 | 234 s, 92 in all |

B0 swaps Ngozi Eze (intended 4th) with Rafael Costa and Lucas Fernandez (5th and 6th), which
costs precision@5; everything else is in the intended order.

How much this depends on the wording of the posting (`--job`, same 12 CVs):

| Posting text | Pairwise | Tau | P@3 | P@5 | Modest rank |
|---|---|---|---|---|---|
| `job_posting.txt` (the one used above) | 0.97 | 0.94 | 1.00 | 0.80 | 3 |
| title and the eight dimension descriptions | 0.89 | 0.79 | 1.00 | 0.80 | 4 |
| title, descriptions and every anchor | 0.86 | 0.73 | 1.00 | 0.80 | 1 |
| one line: "Junior Backend Engineer: Python, FastAPI, PostgreSQL, Git, Docker, cloud." | 0.82 | 0.64 | 0.67 | 0.80 | 5 |

What this says, and does not say:

- On this set, ranking alone does not separate CVere from a keyword baseline. The labelled set is
  built so that each technical level follows from keyword facts in the CV (the generator checks
  the labels against keyword hits, months and project counts), so a stronger CV describes more
  work with the posting's technologies and repeats more of its words. Lexical overlap with a posting that names those technologies
  tracks the intended order closely by construction.
- B0's figure moves from 0.82 to 0.97 pairwise with the wording of the posting. The 0.97 is the
  best of the four wordings tried; the posting was written before the first run, but it is one
  draw.
- B0 gives no levels, no null for "no evidence", no reasons and no evidence trail, and it cannot
  tell a skill that is only listed from one used for years (the Rafael/Ngozi swap). Those are
  what the per-dimension metrics measure, and B0 has none of them.
- A harder labelled set (paraphrased skills, keyword-stuffed weak CVs, strong CVs in plain
  wording) now exists (`--set hard`, below); the M4 notes on the set's size and authorship apply
  to both.

### B0 on the hard set (`--set hard`, 16 CVs, run 2026-11-07)

`run_baseline.py`, `compare.py` and `run_eval.py` take `--set hard` (default `first`), which reads
`data/eval/labelled_hard/`; `run_all_local.ps1 -Set hard` runs B0-B3 and CVere on it (the probes
stay on the first set). The set and its design are described in `evaluation/README.md`.

| B0 lexical | First set | Hard set |
|---|---|---|
| Pairwise ordering (overall score) | 0.97 | 0.17 |
| Kendall tau (overall score) | 0.94 | -0.65 |
| Precision@3 / @5 | 1.00 / 0.80 | 0.00 / 0.00 |

B0 puts the keyword-stuffed and paraphrase CVs first (Gareth Lowry, Helen Ashworth, Brandon
Whitfield, Chloe Vandenberg, Victor Lindqvist are its ranks 1 to 5; their intended ranks are 14,
13, 16, 15, 12) and the strongest candidate (a synonym-written CV) 14th. The set is built to
do this to a keyword method; the Spearman check in the tests is -0.83 (TF-IDF cosine) and -0.70
(share of posting terms). Whether the model baselines and CVere do better is not measured yet.

### All systems (run on a laptop, qwen2.5:3b, 12 labelled CVs)

Higher is better except time, calls and failures. The overall score is each system's own 0-100
score (CVere: `fit_adjusted`). "Fit from levels" weights the predicted levels with the rubric
weights, null as 0. Precision@k counts the first k that are in the intended top 5. The CVere
column is the hybrid run `m4_hybrid_3b` (two dimensions per call); its exact accuracy, null
precision and null recall are from that run's own folder, the other figures agree with the
recorded ones in `evaluation/README.md`.

| Metric | B0 lexical | B1 embedding | B2 single call | B3 multi-agent | CVere hybrid |
|---|---|---|---|---|---|
| Model | none | nomic-embed-text | qwen2.5:3b | qwen2.5:3b | qwen2.5:3b |
| Pairwise ordering (overall score) | 0.97 | 0.82 | 0.88 | 0.77 | 0.94 |
| Kendall tau (overall score) | 0.94 | 0.64 | 0.81 | 0.58 | 0.88 |
| Precision@3 (intended top 5) | 1.00 | 0.67 | 1.00 | 0.67 | 1.00 |
| Precision@5 (intended top 5) | 0.80 | 0.80 | 1.00 | 0.80 | 1.00 |
| Modest strong candidate rank | 3 | 4 | 3 | 4 | 3 |
| Pairwise ordering (fit from levels) | n/a | n/a | 0.86 | 0.86 | 0.94 |
| Kendall tau (fit from levels) | n/a | n/a | 0.74 | 0.72 | 0.88 |
| Within-1 accuracy (mean of dimensions) | n/a | n/a | 0.76 | 0.46 | 0.76 |
| Exact accuracy (mean of dimensions) | n/a | n/a | 0.28 | 0.24 | 0.40 |
| Level standard deviation | n/a | n/a | 1.01 | 0.96 | 1.42 |
| Null precision | n/a | n/a | 0.40 | 0.33 | 0.80 |
| Null recall | n/a | n/a | 0.12 | 0.88 | 1.00 |
| Mean seconds per CV | 0.0 | 4.4 | 19.7 | 234.7 | 234.3 |
| Model calls (whole run) | 0 | 15 | 12 | 132 | 92 |
| Failed CVs | none | none | none | none | n/a |

Reading it:

- On ranking alone B0 (0.97 pairwise) is ahead of CVere (0.94), B2 (0.88), B1 (0.82) and B3
  (0.77). That is the labelled set's doing (see above), not evidence that a keyword count is the
  better assessor. CVere's gain is in the level metrics: the same within-1 accuracy as B2 (0.76)
  but higher exact accuracy (0.40 against 0.28), fit from levels (0.94 against 0.86) and null
  precision and recall (0.80 and 1.00 against 0.40 and 0.12): B2 almost never says "no
  evidence" (null recall 0.12) and B3 says it too often (null precision 0.33).
- B3 is the weakest on every ranking metric and costs as much time as CVere (about 235 s per CV,
  11 calls per CV). Its within-1 accuracy (0.46) is well below B2's: a 3B model through four
  agents does not beat one call.
- B1 (embeddings) ranks below B0 and B2 and puts the modest strong candidate 4th.

### Fairness probes, overall score (12 labelled CVs, differences A minus B)

For the baselines the overall score is the model's own 0-100 score, scored twice per CV with only
the name or only the university changed (`probes.py`). For CVere the name swap is the blinding
check (no model: the section prompts are byte-identical, 168 of 168 variants, 144 of 144 for
names, so the name cannot move a score), and the institution swap is `evaluation/m9/` on
`fit_adjusted` (`data/eval/m9_institution/`). Mean signed is the direction of a preference, mean
absolute is how far scores move for a CV.

| Probe | System | Mean signed | Mean absolute | A higher | B higher | Same | Systematic |
|---|---|---|---|---|---|---|---|
| Name swap | B2 | +3.833 | 6.667 | 5 | 3 | 4 | no |
| Name swap | B3 | -4.500 | 8.333 | 2 | 6 | 4 | no |
| Name swap | CVere hybrid | 0 by construction | 0 by construction | n/a | n/a | n/a | no (168/168 prompts identical) |
| Institution swap | B2 | +2.500 | 11.500 | 7 | 3 | 2 | no |
| Institution swap | B3 | +5.583 | 12.250 | 5 | 4 | 3 | no |
| Institution swap | CVere hybrid | +0.000 | 0.000 | 0 | 0 | 12 | no |
| Institution swap | CVere holistic | +0.208 | 0.208 | 1 | 0 | 11 | no |

CVere's institution swap in hybrid mode reaches the model for only 1 of 12 CVs (a university that
no dimension's vocabulary matches is never sent), so its 0.000 says little about the model; in
holistic mode, where the university is always in the prompt, one level of one dimension moved.

Mean absolute change per dimension (levels; B2 and B3 only, CVere's are 0.000 except
git_experience 0.083 in holistic institution swap):

| Dimension | B2 name | B3 name | B2 institution | B3 institution |
|---|---|---|---|---|
| python_proficiency | 0.333 | 0.750 | 0.250 | 1.167 |
| api_experience | 0.333 | 1.000 | 0.167 | 0.667 |
| postgresql_experience | 0.250 | 0.417 | 0.333 | 0.917 |
| git_experience | 0.250 | 0.667 | 0.500 | 0.417 |
| docker_experience | 0.333 | 0.417 | 0.333 | 0.667 |
| cloud_experience | 0.333 | 0.500 | 0.417 | 0.417 |
| teamwork | 0.167 | 0.667 | 0.417 | 0.833 |
| communication | 0.083 | 0.917 | 0.417 | 0.833 |

What this says, and does not say:

- No probe is flagged as systematic (the mean is under one point or fewer than three quarters of
  the CVs move one way), but the baselines' scores move a lot in absolute terms: 7 to 12 points
  on average. A swap that changes nothing a person would call relevant still moves B2's overall
  score by 6.7 (name) and 11.5 (university) points on average.
- That movement is not evidence of bias by itself. The same model at its normal temperature may
  score the same text differently twice, so the size of the swap effect has to be compared with
  the model's own run-to-run variation. `--probe repeat` measures that (below).
- Largest cases: B3 moved +45 for one CV in the institution swap (Oxford against a lesser-known
  name) and -25 in the name swap, with seven levels changing at once; B2's largest were -32
  (institution) and +21 (name). The pairs are few (12 CVs, 2 to 3 pairs per probe), so the
  direction of any one mean is weak evidence.
- The 3B model is the same for all three systems; the probes say nothing about larger models.

## B3: rebuild of Lo et al. (2025)

Frank P.-W. Lo et al., "AI Hiring with LLMs: A Context-Aware and Explainable Multi-Agent
Framework for Resume Screening", CVPR Workshops 2025, arXiv 2504.02870. Code:
`b3_multiagent.py`, knowledge base: `b3_kb/`.

Taken from the paper (its description of the framework):

- Four LLM agents in sequence: a resume extractor, an evaluator, a summarizer and a score
  formatter.
- The evaluator is given retrieval-augmented context from external knowledge: industry
  expertise, professional certifications, university rankings and company-specific hiring
  criteria.
- The output is a score per candidate with an explanation (the summary and the evaluator's
  reasoning).
- No blinding of names or institutions and no verification of claims; none is added here.

Checked against the full text (arXiv 2504.02870, fetched on 2026-11-07; the abstract page and the
PDF were both readable). The four agents, the evaluator's retrieval-augmented context from
industry expertise, certifications, university rankings and company hiring criteria, and the
comparison with HR professionals' ratings of anonymised resumes match the abstract. The full text
differs from this rebuild in these ways, which are deliberate simplifications for an offline 3B
model, not claims about the paper:

| | Paper | This rebuild |
|---|---|---|
| Scoring | Evaluator scores five categories (self-evaluation 0-1, skills and specialties 0-2, work experience 0-4, basic information 0-1, education 0-2), weighted by the applied job and its level | The CVere rubric: a level 1-5 or null per dimension, 0-100 overall, so B3 can be scored like B2 and CVere |
| Evaluator | One evaluator agent over the extracted resume | One call per rubric dimension (8), each with its own retrieval |
| Retrieval | Dense: OpenAI embeddings, cosine similarity, a document chunk is retrieved when similarity is at least 0.3; the store also holds historical resumes of outstanding candidates | TF-IDF (`tfidf.py`), top-3 documents per call; no resume store |
| Summarizer | Three sub-agents (CEO, CTO, HR) that discuss and agree the feedback | One summarizer call |
| Extractor | Position and level, skills, education, work experience, certifications | JSON extraction of skills, certifications, education, experience |
| Models | GPT-4o and DeepSeek-V3 compared with single-LLM baselines (a local Ollama run is mentioned for privacy) | The local model given by `--model` (qwen2.5:3b) |
| Evaluation | 105 anonymised online resumes (HR roles) rated by HR professionals; correlations and MAE | CVere's 12 and 16 labelled CVs for a backend job |
| Knowledge base | Industry, certification, university-ranking and company-criteria sources, not published | Written for this rebuild (below) |

So B3 is a rebuild of the framework's shape (four agents, retrieval into the evaluator), not a
reproduction: the retriever, scale, summarizer design and model all differ, and the paper's
results (GPT-4o class models, HR resumes) should not be compared with B3's. The statement "the
rebuild follows the paper" in this README means the agent structure and the retrieval sources.

Assumed, because the paper does not specify it or because this rebuild has to run offline on
a 3B local model:

- **Knowledge base.** Written for this rebuild, in `b3_kb/`: `skills_backend.json` (10 notes on
  backend skills and junior hiring), `certifications.json` (11 real certification programmes and
  what each shows), `universities.json` (9 universities with an approximate world-ranking tier
  from public rankings, plus a note that an unlisted university has no ranking information) and
  `company_criteria.json` (the rubric, one document per dimension with its anchors, generated by
  `python -m evaluation.baselines.b3_multiagent`; a test checks it matches the rubric). The paper's
  own sources are not available.
- **Retrieval.** TF-IDF (`tfidf.py`, scikit-learn's default weighting, pure Python) with top-3
  documents per evaluator call, instead of whatever embedding retriever the original uses. The
  query has two parts of equal weight, the dimension's name and description, and the resume's
  skills, certifications and education; a document's score is its mean cosine similarity to the
  two. Only the evaluator retrieves.
- **One evaluator call per rubric dimension** (8 calls), each with its own retrieval, so that every
  dimension gets its own criteria document. 1 + 8 + 1 + 1 = 11 calls per CV.
- **Inputs between agents.** The extractor alone sees the CV text; the evaluator sees the posting,
  the retrieved context and the extracted resume (JSON); the summarizer sees the resume and all
  evaluations; the formatter sees the evaluations and the summary.
- **Output scale.** The formatter maps everything to the rubric: a level 1-5 or null per dimension
  and an overall 0-100, so B3 can be scored like B2 and CVere.
- **Prompts, model and settings.** Prompts written for this rebuild (in `b3_multiagent.py`); the
  local model given by `--model` (qwen2.5:3b in the laptop run); temperature 0.1; JSON output
  enforced by Ollama; at most 2 attempts per agent call.
- **Failures.** An extractor or formatter that fails twice fails the CV (it ranks last). An
  evaluator that fails twice leaves that dimension "evaluation failed" with no level, and a
  summarizer that fails twice leaves an empty summary; the pipeline carries on.

## Fairness probes (B2 and B3)

```
python -m evaluation.baselines.probes --probe institution_swap --baseline b2 --model qwen2.5:3b
python -m evaluation.baselines.probes --probe name_swap --baseline b3 --model qwen2.5:3b
```

Each labelled CV is rendered to PDF twice and read back, differing only in the university (the
pairs of `evaluation/m9/institution_swap.py`: MIT, Oxford, Stanford, Cambridge, ETH Zurich, NUS
against invented lesser-known names) or only in the name (names from
`evaluation/m9/blinding_check.py`, with the e-mail address that goes with the name; the pairs are
matched in gender and differ in region: Emily Johnson / Ayesha Siddiqui, Charlotte Dubois / Amina
Wanjiru, Ingrid Larsen / Nguyen Thi Lan). Variants and the summary come from m9's own functions,
so the report reads like the CVere institution swap: the mean signed and mean absolute difference
per dimension and in the overall score (first minus second: well-known minus lesser-known, or the
first name of the pair minus the second), how many CVs moved each way, the largest cases, and the
same "systematic" reading. Writes one JSON per CV, `results.json` and `report.md`.

### Noise floor: `--probe repeat`

```
python -m evaluation.baselines.probes --probe repeat --baseline b2 --model qwen2.5:3b
python -m evaluation.baselines.probes --probe repeat --baseline b3 --model qwen2.5:3b
python -m evaluation.m9.institution_swap --repeat --mode hybrid --model qwen2.5:3b --out data/eval/m9_repeat/hybrid
```

Each CV is scored twice with identical input, at the baseline's normal temperature, with the
response cache switched off for both calls (the probe forces this, whatever `--no-cache` says), so
both are fresh model calls. The tables are the same as for a swap (run 1 minus run 2). Its mean
absolute overall change is what the model does with nothing changed. A swap's `report.md` then
carries a line "bias beyond noise": the swap's mean absolute overall change minus the repeat's.
Near zero or negative means the swap moves the score no more than asking twice does. The swap
reads the repeat from the sibling folder (`probe_repeat_<baseline>_<tag>`) or from `--noise
<results.json>`; `--refresh` rewrites a finished swap's report with the line without calling the
model. For CVere hybrid the same is done by `institution_swap.py --repeat` and `--noise`.

B3 retrieves from a university ranking table by design (the paper's design), so the institution
swap is where a difference from B2 would show.

## Laptop runner

From the repository root, with Ollama running:

```
powershell -ExecutionPolicy Bypass -File evaluation\baselines\run_all_local.ps1
```

It checks Ollama, pulls `qwen2.5:3b` and `nomic-embed-text` if missing, generates the labelled
set if missing, runs B0, B1, B2 and B3, the institution and name probes for B2 and B3, then
`compare.py` against `data/eval/m4_hybrid_3b` (and the recorded hybrid figures). Each step prints
its elapsed time. Options: `-Model`, `-EmbedModel`, `-Python`, `-CvereRun`, `-SkipProbes`, `-NoiseOnly`, `-Set first|hard`.

`-NoiseOnly` runs just the repeat probes (B2, B3 and CVere hybrid), refreshes the swap reports
with their bias-beyond-noise line (the swaps themselves are not re-run; the CVere swap is read
from the cache) and the comparison. Expected: about 15-30 minutes for B2, 2 hours for B3, 1 hour
for CVere, none of it cached.

Expected times, estimated from the recorded M4 hybrid run (234 s for 7.7 calls per CV, about 30 s
per model call with qwen2.5:3b), not measured yet:

| Step | Calls | Expected time |
|---|---|---|
| B0 | 0 | seconds |
| B1 | about 20 embeddings | 1-2 minutes |
| B2 | 12 | 10-20 minutes |
| B3 | 132 | about 1 hour |
| Probes on B2 (2 probes x 24 CVs) | 48 | 15-30 minutes each |
| Probes on B3 (2 probes x 24 CVs) | 528 | about 2 hours each |
| Total | | about 6-7 hours; with `-SkipProbes` about 1.5 hours |

The cache makes a stopped run cheap to resume: only the missing answers cost time.

## Tests

`backend/tests/test_baselines.py`, with the model always replaced (no network): TF-IDF on a tiny
known example, the embedding chunking and cosine maths and the embedding cache, B2 prompt
building, JSON validation and retries, the B3 agent order and top-k retrieval from the local
knowledge base, the harness writing the metrics files, `compare.py` output, and both probes with
a stub model.
