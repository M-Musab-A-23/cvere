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
  wording) is needed before ranking figures can favour one system; the M4 notes on the set's
  size and authorship apply here too.

### B1, B2, B3 and the probes

Not run yet: they need Ollama, and are run on a laptop with `run_all_local.ps1` (below).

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

Assumed, because the paper does not specify it or because this rebuild has to run offline on
a 3B local model (these details were not checked against the full text and should be before the
results are cited):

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
its elapsed time. Options: `-Model`, `-EmbedModel`, `-Python`, `-CvereRun`, `-SkipProbes`.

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
