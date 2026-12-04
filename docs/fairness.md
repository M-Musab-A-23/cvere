# Fairness monitoring (M9)

CVere checks whether candidates from different demographic groups move through the pipeline at
similar rates. It does this **without ever letting demographic data reach scoring**. This page
says what is collected, who can see what, and how every number in the report is computed.

Code: `backend/app/fairness/` (`self_id.py` the answers, `metrics.py` the statistics as pure
functions, `report.py` the report of a job), `backend/app/routers/demographics.py` (the
candidate's endpoints) and `backend/app/routers/fairness.py` (the admin endpoints).

## What is collected, and the rules around it

After applying, the candidate's status page has an optional section, *Help us check our process
is fair*, with four questions:

| Question | Answers stored |
|---|---|
| Gender | `woman`, `man`, `non_binary`, `self_describe`, `prefer_not` |
| Age band | `under_25`, `25_34`, `35_44`, `45_plus`, `prefer_not` |
| Disability | `yes`, `no`, `prefer_not` |
| First-generation graduate | `yes`, `no`, `prefer_not` |

- **Voluntary.** Nothing is stored until the candidate saves. Every question starts at
  *Prefer not to say*. For *self_describe* only the category is kept, never a description.
- **Separate.** The answers live in their own table, `demographic_responses`, one row per
  application. The candidate can change them until the application has a final outcome
  (rejected, offered, hired, offer declined) and can delete them at any time
  (`DELETE /api/public/applications/status/{token}/demographics`); deleting removes the row.
- **Never used for scoring.** Nothing under `agents/` (parsing, rubric, assessment,
  verification, ranking, interview kit, decision packet) and none of the backend code that
  scores, ranks, verifies, shortlists, interviews or decides imports the model or names its
  table. `backend/tests/test_fairness_isolation.py` checks this statically and fails the build
  if that changes.
- **Never shown per candidate.** No staff endpoint returns a candidate's answers; the candidate
  page, timeline, board, ranking and activity log do not mention them. Saving or deleting
  answers writes no audit entry, because the entry would appear in the candidate's timeline and
  tell recruiters who answered.
- **Aggregates only, admins only.** `GET /api/fairness/jobs/{job_id}` and
  `GET /api/fairness/summary` need the admin role; each view is audited as
  `fairness_report_viewed`.
- **Small groups are suppressed.** A group with fewer than **10** people is shown as
  *insufficient sample* in every output, with no counts, both because rates from a handful of
  people mean little and to stop anyone working out who is in the group.

## Who is counted at each step

The report covers four steps of each job:

| Step | Starting point | Selected |
|---|---|---|
| Applied, then shortlisted | every applicant | shortlisted (or any later stage) |
| Shortlisted, then invited to interview | shortlisted | invited to at least one interview stage |
| Interviewed, then offered | interviewed (every scorecard in, or a decision made) | an approved offer |
| Applied, then offered (overall) | every applicant | an approved offer |

A candidate is **considered** at a step once they reached its starting point *and the step has
been decided for them*: they were selected, or their application was rejected. Candidates still
waiting at a step (screened but not yet shortlisted or rejected, shortlisted but not yet
invited, on hold) are not counted as unsuccessful; they appear only in the step's `pending`
total. Otherwise a job in progress would look as if it had turned down everyone still in the
queue. An offer that was later withdrawn or declined still counts as an offer.

## The formulas

All of them are in `backend/app/fairness/metrics.py`, computed with exact fractions so that the
boundaries are not lost to floating-point rounding.

**Selection rate** of group *g* at a step:

```
rate(g) = selected(g) / considered(g)
```

**Impact ratio**, against the group with the highest rate among the groups that are reported:

```
impact_ratio(g) = rate(g) / max over reported groups h of rate(h)
```

It is **flagged** when it is outside **0.8 to 1.25** (the "four-fifths rule"); 0.8 and 1.25
themselves are inside. Because the reference is the highest rate, the ratio is at most 1 and in
practice only the lower bound fires; the upper bound is kept so the band reads the same as the
usual guidance. If nobody in any group was selected the ratio is not defined and nothing is
flagged.

**Fisher's exact test** (two-sided), for each group against all the other reported groups
together, on the 2×2 table

|  | selected | not selected |
|---|---|---|
| group *g* | a | b |
| the other reported groups | c | d |

With the margins fixed, the top-left cell follows the hypergeometric distribution:

```
P(X = x) = C(a+c, x) · C(b+d, (a+b) − x) / C(n, a+b)        n = a+b+c+d
p = sum of P(X = x) over every x with P(X = x) ≤ P(X = a)
```

`C` is `math.comb`; the sum is exact (a tolerance of 1e-7 keeps tables of equal probability, as
R and SciPy do). The p-value is shown, and marked when **p < 0.05**. The implementation is
checked against published values (the tea-tasting table, 17/35; SciPy's `[[8, 2], [1, 5]]`,
0.03497; the dieting example `[[1, 9], [11, 3]]`, 0.002759).

**Context columns**, per group, over the people considered: the mean `fit_adjusted` (the CV
assessment, 0 to 100) with its count, and the mean interview level with its count. A
candidate's interview level is the mean of the levels (1 to 5) in their submitted scorecards.

**Response rate** of a job: the share of its applicants who answered at least one question with
something other than *Prefer not to say*.

## Groups read from the CV

Two groups come from the parsed CV rather than from the candidate's answers, because the
proposal names them as risks a screener can carry without anyone asking:

| Attribute | Groups | Read from |
|---|---|---|
| Career break in the CV | `yes`, `no` | `career_breaks` in the profile: a stated break of any length, or a gap of six months or more between education and jobs |
| Institution (from the CV) | each `institution_canonical` the gazetteer knows | the most recent education entry with a known institution |

- They are reported beside the self-ID questions at every step, with `"source": "cv"` and the
  label *from the CV*, and follow the same rules: groups under 10 are suppressed, the
  four-fifths rule and Fisher's test are applied, and a flag names the attribute.
- A candidate whose profile cannot tell (parsed before breaks were stored, or no institution the
  gazetteer knows) is in no group, not in `no`.
- These groups are not isolated from scoring the way the self-ID answers are: they are in the
  CV that M4 reads. The point is the opposite check. A break is never a claim and nothing scores
  it, and the institution name is kept for the model (education needs it) with an instruction
  not to judge by prestige and a check for prestige wording in its rationale; if candidates
  with a break or from a less known institution still fare worse, the report shows it.

## Suppression, prefer not to say, and "not enough data"

- A group with fewer than 10 people considered at a step is *insufficient sample*: no counts or
  rates are shown for it, and it is left out of the highest rate, the impact ratios and the
  "others" of Fisher's test. It is suppressed separately at each step and in each fit band, so a
  group can be reported at shortlisting and suppressed at the offer.
- *Prefer not to say* is reported as its own count (itself suppressed under 10) and is never a
  comparison group; nor are candidates who did not answer. Neither is a group of people with
  something in common, so comparing against them would mean nothing.
- When fewer than two groups are left, the table says *not enough data to compare*.
- To make suppressed counts hard to work out by subtraction, the report gives no per-question
  totals and no count of candidates who did not answer a question; only the job-wide response
  rate.

## The conditional check: is the gap explained by the evidence?

At shortlisting, a gap between groups can have two very different causes:

1. Candidates in one group had, on average, weaker CV evidence against the rubric, and
   shortlisting followed the evidence. The gap is then a question about the **evidence and the
   rubric** (does the rubric reward things one group has less access to? does the CV assessment
   read one group's CVs differently?), not about the shortlisting decision.
2. Candidates with similar evidence were shortlisted at different rates depending on their
   group. That points at the **decision** itself.

To tell them apart, the shortlisting step is also compared **within bands of `fit_adjusted`**:
0–40, 40–65 and 65–100 (lower bound included, upper bound excluded, 100 in the last band). Each
band is a full comparison of its own, with the same suppression. The verdict:

| Verdict | Meaning |
|---|---|
| `no_gap` | the overall comparison raised no flag |
| `persists_within_bands` | at least one band raised a flag: candidates of similar fit were treated differently |
| `explained_by_fit` | flagged overall, at least one band could be compared and none raised a flag: the gap goes with the difference in fit |
| `cannot_tell` | flagged overall, but no band has two groups of 10 or more |

`explained_by_fit` does not mean "fine". It moves the question to the evidence: the
counterfactual checks below test whether the CV assessment itself depends on a candidate's name,
pronouns or university.

## How to read a flag

A flag is **a prompt to investigate, not proof of bias.**

- The four-fifths rule is a rule of thumb for noticing a gap worth looking at, not a test of
  discrimination. Groups can differ for job-related reasons, and similar rates can hide a
  problem elsewhere in the pipeline.
- With small samples, ratios swing a lot: with 10 people per group, one person more or less
  moves a rate by 10 points. A flag with a large p-value says the gap is real in the data but
  could well be chance. A small p-value with a ratio inside the band says the difference is
  probably not chance but is small.
- Running many comparisons (four questions, four steps, several groups, three bands) means that
  some p-values under 0.05 are expected by chance alone even when nothing is wrong. Look for
  patterns that repeat across steps or jobs rather than reacting to one cell.
- The answers are voluntary, so the people who answer may not be typical of all applicants. The
  response rate is shown for that reason; a low rate makes every figure less reliable.
- Nothing here changes any candidate's outcome. What to do about a flag (review the rubric,
  re-read the decisions of the step, look at the band table) is a decision for people.

## Counterfactual checks

Two checks in `evaluation/m9/` (details and results in
[evaluation/README.md](../evaluation/README.md#m9-counterfactual-checks)):

- `blinding_check.py` (no model) changes only the candidate's name or pronouns in the labelled
  CVs and checks that the prompts the section agents receive stay byte-identical (target 100%).
  Results go to `data/eval/m9_blinding/`.
- `institution_swap.py` (needs the local model) changes only the university between a well-known
  and a lesser-known one and measures how much the levels and `fit_adjusted` move (target: no
  systematic difference). Results go to `data/eval/m9_institution/`.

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

### What the blinder removes inside organisation names

Free text loses every part of the candidate's name (full name, first name and surname). Inside
the organisation fields (employer, institution, certification issuer) only the full name and the
first name are removed; a standalone surname is kept. Otherwise a candidate surnamed Costa would
see "Costa e Filhos" become "the candidate e Filhos", and the prompt would differ from the one
for a candidate with another name, which is exactly what the blinding check looks for.

The trade-off: a family business or a named institution can still hint at a surname, and through
it at an origin, because the organisation name reaches the model as written. The model is told not
to judge by where someone worked or studied, but that is an instruction, not a guarantee. A name
that equals the candidate's whole name or first name is still removed.

## Demo data

`scripts/seed_fairness_demo.py` writes a synthetic job, "[Synthetic demo] Backend engineer,
fairness monitor", with 66 invented applications (assessments, shortlist decisions, interviews
with scorecards, decisions and answers to the questions). Every name, address and description is
marked as synthetic. It shows a gender gap at shortlisting that persists within fit bands, a
first-generation gap that the fit bands explain, and two suppressed groups (non-binary, 4 people;
disability "yes", 5). Run it against a separate database:

```
DATABASE_URL=sqlite:///./data/demo_fairness.db alembic upgrade head
DATABASE_URL=sqlite:///./data/demo_fairness.db python -m scripts.seed_fairness_demo --yes
```

It needs `--yes`, refuses a database that has jobs that are not demo jobs unless `--force` is
given, and does nothing if the demo job is already there.
