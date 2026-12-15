# Baseline Implementation Verification

**CVere: Beyond Automation: Leveraging Agentic AI to Optimize Talent Acquisition Pipelines**

Final Year Design Project, Bachelor of Software Engineering, SEECS, NUST.
Team: Muhammad Musab Abdullah, Abdul Manan, Abdul Rehman. Advisor: Dr. Syed Imran Ali.

This document records what was implemented as the baseline for the Mid Defense, how it was
verified, and what the verification does and does not show. The full method of each run is in
[evaluation/README.md](../evaluation/README.md) and [evaluation/baselines/README.md](../evaluation/baselines/README.md);
the requirements and tests are in the [traceability matrix](traceability.md).

## 1. What the baseline is

Two things are called a baseline in this project.

1. **The minimum viable system (MVS).** All seven stages of the pipeline work end to end on a
   laptop with a local 3B model: job and rubric, application and CV parsing, claim checking and
   scoring, ranking, interviews, decision and offer, with fairness monitoring and a recruiter
   workspace. The requirements are FR-01 to FR-88 and NFR-01 to NFR-33 ([SRS](srs.md)).
2. **The comparison systems B0 to B3.** Four simpler systems run on the same labelled CVs and the
   same metrics, so that a claim that CVere is better has something to be measured against.

## 2. Comparison systems

| | System | Model calls per CV |
|---|---|---|
| B0 | TF-IDF cosine similarity of the posting and the CV | 0 |
| B1 | Embedding similarity (nomic-embed-text), CV cut into overlapping chunks | 1 to 2 |
| B2 | One prompt with the CV and the rubric; levels 1 to 5 and a 0 to 100 score | 1 |
| B3 | Rebuild of the four agent framework of Lo et al. (2025), with retrieved context | 11 |

B3 keeps the structure of the published design and is simplified for an offline 3B model (the
differences are listed in `evaluation/baselines/README.md`). All systems read the same text from
the same generated PDFs and the same posting, which was written before any baseline ran and was
not changed afterwards.

## 3. Results on 12 labelled CVs (qwen2.5:3b, recorded 7 November 2026)

| Metric | B0 | B1 | B2 | B3 | CVere hybrid |
|---|---|---|---|---|---|
| Pairwise ordering | 0.97 | 0.82 | 0.88 | 0.77 | 0.94 |
| Kendall tau | 0.94 | 0.64 | 0.81 | 0.58 | 0.88 |
| Within one level / exact (levels) | n/a | n/a | 0.76 / 0.28 | 0.46 / 0.24 | 0.76 / 0.40 |
| Null precision / recall | n/a | n/a | 0.40 / 0.12 | 0.33 / 0.88 | 0.80 / 1.00 |
| Mean seconds per CV | 0.0 | 4.4 | 19.7 | 234.7 | 234.3 |
| Model calls, whole run | 0 | 15 | 12 | 132 | 92 |

Fairness probes (mean signed and mean absolute change of the overall score over 12 CVs):

| Probe | B2 | B3 | CVere hybrid |
|---|---|---|---|
| Name swap | +3.833 / 6.667 | -4.500 / 8.333 | 0 / 0 (168 of 168 prompts byte identical) |
| Institution swap | +2.500 / 11.500 | +5.583 / 12.250 | 0.000 / 0.000 |

What this shows, and what it does not:

- On ranking alone the lexical baseline B0 is as good as CVere on this set, because the labelled
  set was built from keyword facts. The ranking is therefore not the evidence for CVere; the
  evidence is in the level metrics (null precision and recall, within one level), in the
  blinding result, and in the fact that each score carries cited evidence that B0 to B3 cannot give.
- B3 used 132 calls and ranked below B2, which used 12. With a 3B model, more agent calls did not
  mean a better result.
- The swap differences of B2 and B3 are large but are not separated from the model's run to run
  variation; CVere's difference is exactly zero because the model never sees the name.
- The set has 12 synthetic CVs. It shows that the pipeline works and how it compares; it is not
  a validation on real applicants.

## 4. Verification by module

| Module | What was run | Result | Limit |
|---|---|---|---|
| M2 rubric | 10 JD benchmark, fallback mode (28 Nov) | Coverage recall 90.0%, precision 100%, must-have F1 71.0%, anchor observability 0.608, 0% fairness warnings | Must-have precision is 56.7% |
| M2 rubric | 18 scraped JDs against O*NET and ESCO, fallback (29 Nov) | Recall 71.5%, groundedness 82.6%, F1 76.7% | Must-have F1 34.5% |
| M2 hybrid | 5 JD live slice, arms A to E (7 Dec) | Per dimension raised F1 from 75.4% to 80.5% and evidence alignment from 80% to 100%, at 2.3 times the latency; sparse gate flagged 100% of sparse postings with 0% false positives | One run per arm, 5 JDs; the critic did not beat single shot on must-have F1 |
| M3 parsing | 10 case base set and 15 case stress set | All targets met, all metrics 1.00 | Synthetic CVs, so a regression test and not a validation |
| M4 scoring | Hybrid mode, 2 dimensions per call | Pairwise 0.94, tau 0.88, 5 of 5 targets | Exact accuracy stays near 0.4 |
| M5 verification | Live check on a real GitHub profile and arXiv and Crossref identifiers | Supported, contradicted and unverifiable results as designed; absence never contradicts | Needs the network; not in CI |
| M6 ranking | 12 labelled CVs | Precision at 5 and recall at 5 both 100%; suggested shortlist precision and recall 100% | Recall at 3 is 60% |
| M9 fairness | Blinding check, 168 variants | 168 of 168 byte identical | Counterfactual on prompts, not on real outcomes |
| Queue | Real run | Jobs, priorities, retries and recovery as specified | Single machine |

## 5. Software verification

| Check | Result (15 December 2026) |
|---|---|
| Backend tests (`pytest backend`) | 1912 passed, 4 skipped, 1916 collected |
| Agent tests (`pytest agents`) | 170 passed, 3 failed (they read a developer's local `agents/.env`; see the [test plan](test-plan.md)) |
| Frontend tests (`vitest`) | 1006 passed in 118 files |
| Coverage of `backend/app` and `agents` | 95% of 15488 statements (97.5% and 92.9% separately) |
| Requirements with an automated test | 117 of 121; the other 4 by inspection, demonstration or evaluation |
| Version control | Pull requests with required checks (commit hygiene, backend, frontend, end to end) and one review |

## 6. Reproducing the results

```
python -m evaluation.m4.make_labelled_set
python -m evaluation.baselines.run_baseline --baseline b2 --model qwen2.5:3b --out data/eval/b2_single_qwen2_5_3b
python -m evaluation.baselines.compare data/eval/b0_lexical data/eval/b2_single_qwen2_5_3b data/eval/m4_hybrid_3b --out data/eval/baselines_comparison.md
python -m evaluation.m9.blinding_check
pytest backend -q
```

Model answers go through a disk cache, so a repeated run with the same prompts gives the same
numbers; the commands for every other run are in `evaluation/README.md`.
