# Evaluation

- `baselines/`: B1 embedding similarity, B2 single model call, B3 fixed-category multiagent rebuild
- `m4/`: scoring calibration for the section agents (below)

Evaluation data lives in `data/`, which is never committed.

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
