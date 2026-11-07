"""The baselines (evaluation/baselines): TF-IDF, embeddings, the single-call and multi-agent
baselines, the harness, the comparison and the probes. The model is always replaced."""

import json
import math

import pytest

from backend.app import llm
from backend.app.config import settings
from evaluation.baselines import common, run_baseline
from evaluation.baselines.b0_lexical import LexicalBaseline
from evaluation.baselines.tfidf import TfidfIndex, cosine, tokenize
from evaluation.m4 import make_labelled_set as gen

DIMENSIONS = json.loads(gen.RUBRIC.read_text(encoding="utf-8"))["dimensions"]
KEYS = [d["key"] for d in DIMENSIONS]


@pytest.fixture(scope="module")
def labelled(tmp_path_factory):
    """The labelled set, generated once into a temporary folder."""
    out = tmp_path_factory.mktemp("labelled")
    gen.build(out)
    return out


@pytest.fixture
def no_cache(monkeypatch, tmp_path):
    """No cache on disk; the settings a run changes are put back afterwards."""
    monkeypatch.setattr(settings, "llm_cache", False)
    monkeypatch.setattr(settings, "llm_model", settings.llm_model)
    monkeypatch.setattr(settings, "llm_cache_dir", str(tmp_path / "cache"))


# ---------- TF-IDF ----------
def test_tokenize_drops_stop_words_and_single_letters():
    assert tokenize("I built a REST API with Python 3 and C++") == [
        "built",
        "rest",
        "api",
        "python",
        "c++",
    ]


def test_tfidf_on_a_tiny_known_example():
    index = TfidfIndex(["python api", "python docker"])
    # idf = ln((1 + n) / (1 + df)) + 1 with n = 2: python is in both, api in one
    assert index.idf["python"] == pytest.approx(1.0)
    assert index.idf["api"] == pytest.approx(math.log(1.5) + 1)
    w = math.log(1.5) + 1
    v = index.vector("python api")
    assert v["python"] == pytest.approx(1 / math.sqrt(1 + w * w))
    assert v["api"] == pytest.approx(w / math.sqrt(1 + w * w))
    # the two documents share only "python"
    assert cosine(index.vectors[0], index.vectors[1]) == pytest.approx(1 / (1 + w * w))
    assert cosine(v, v) == pytest.approx(1.0)
    assert cosine({}, v) == 0.0


def test_top_k_orders_by_similarity_and_skips_unrelated_documents():
    index = TfidfIndex(["docker containers", "python api fastapi", "gardening tips", "python"])
    assert [i for i, _ in index.top_k("python fastapi api", 3)] == [1, 3]
    assert index.top_k("python fastapi api", 1)[0][0] == 1


def test_b0_ranks_the_matching_cv_first():
    job = "Backend engineer: Python, FastAPI, PostgreSQL, Docker."
    cvs = [
        "Built Python services with FastAPI on PostgreSQL, deployed with Docker.",
        "Python scripts for data cleaning.",
        "Florist and wedding decorator.",
    ]
    baseline = LexicalBaseline(job, DIMENSIONS, cvs)
    scores = [baseline.evaluate(text)["score"] for text in cvs]
    assert scores[0] > scores[1] > scores[2] == 0.0
    assert all(0 <= s <= 100 for s in scores)


# ---------- scoring ----------
def test_ranking_metrics_reuse_the_m4_definitions():
    labels = {s: {"intended_rank": r} for s, r in zip("abcdef", range(1, 7), strict=True)}
    perfect = {s: 10.0 - i for i, s in enumerate("abcdef")}
    out = common.ranking_metrics(perfect, labels)
    assert out["pairwise"] == 1.0 and out["kendall_tau"] == 1.0
    assert out["precision_at_3"] == 1.0 and out["precision_at_5"] == 1.0
    # f (intended 6th) in the top 3 instead of c
    swapped = {**perfect, "f": 9.5, "c": 1.0}
    assert common.ranking_metrics(swapped, labels)["precision_at_3"] == pytest.approx(2 / 3)
    # a CV without a score ranks last
    assert common.ranking({"a": None, "b": 1.0, "c": 3.0}) == ["c", "b", "a"]


def test_levels_fit_uses_the_rubric_weights_with_null_as_zero():
    assert common.levels_fit(dict.fromkeys(KEYS, 5), DIMENSIONS) == 100.0
    assert common.levels_fit(dict.fromkeys(KEYS), DIMENSIONS) == 0.0
    only_python = {k: (5 if k == "python_proficiency" else None) for k in KEYS}
    assert common.levels_fit(only_python, DIMENSIONS) == pytest.approx(25.0)


# ---------- harness ----------
def test_harness_runs_b0_and_writes_the_metrics_files(labelled, tmp_path, no_cache):
    out = tmp_path / "b0"
    result = run_baseline.run("b0", "", labelled, out, log=lambda *_: None)
    files = {p.name for p in out.iterdir()}
    assert {"metrics.json", "metrics.md"} <= files and len(files) == 14
    metrics = json.loads((out / "metrics.json").read_text())
    assert metrics["run"]["baseline"] == "b0" and metrics["run"]["model"] == "none"
    for key in ("pairwise", "kendall_tau", "precision_at_3", "precision_at_5", "mean_seconds"):
        assert metrics[key] is not None
    assert metrics["model_calls"] == 0 and metrics["cvs"] == 12 and not metrics["failed"]
    assert "per_dimension" not in metrics  # no levels from a similarity score
    assert result["pairwise"] == metrics["pairwise"]
    record = json.loads((out / "kwame_mensah.json").read_text())
    assert 0 <= record["score"] <= 100 and record["error"] is None
    assert "Pairwise ordering" in (out / "metrics.md").read_text()


def test_harness_records_a_failure_and_carries_on(labelled, tmp_path, monkeypatch, no_cache):
    def broken(self, text):
        if "Kwame" in text:
            raise RuntimeError("boom")
        return {"score": 50.0}

    monkeypatch.setattr(LexicalBaseline, "evaluate", broken)
    run_baseline.run("b0", "", labelled, tmp_path / "x", log=lambda *_: None)
    metrics = json.loads((tmp_path / "x" / "metrics.json").read_text())
    assert metrics["failed"] == ["kwame_mensah"]
    assert (
        "RuntimeError: boom"
        in json.loads((tmp_path / "x" / "kwame_mensah.json").read_text())["error"]
    )


def test_main_needs_the_labelled_set(tmp_path, capsys):
    code = run_baseline.main(["--baseline", "b0", "--out", str(tmp_path / "o"), "--data", "nope"])
    assert code == 2 and "make_labelled_set" in capsys.readouterr().out


def test_main_needs_the_model_server_for_model_baselines(labelled, tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "is_available", lambda: False)
    args = ["--baseline", "b2", "--out", str(tmp_path / "o"), "--data", str(labelled)]
    assert run_baseline.main(args) == 2


# ---------- B1: embeddings ----------
def test_chunking_overlaps_and_covers_every_word():
    from evaluation.baselines.b1_embedding import chunks

    words = [f"w{i}" for i in range(25)]
    parts = chunks(" ".join(words), size=10, overlap=3)
    assert [p.split()[0] for p in parts] == ["w0", "w7", "w14", "w21"]
    assert all(len(p.split()) == 10 for p in parts[:-1]) and parts[-1].split()[-1] == "w24"
    assert parts[1].split()[:3] == ["w7", "w8", "w9"]  # the last 3 words of the first chunk
    assert chunks("short text", size=10, overlap=3) == ["short text"]
    assert chunks("   ") == []
    assert len(chunks(" ".join(words[:17]), size=10, overlap=3)) == 2
    with pytest.raises(ValueError):
        chunks("a b", size=3, overlap=3)


def test_embedding_cosine_and_mean():
    from evaluation.baselines.b1_embedding import cosine as vcos
    from evaluation.baselines.b1_embedding import mean_vector

    assert vcos([1, 0], [0, 1]) == 0.0
    assert vcos([1, 2], [2, 4]) == pytest.approx(1.0)
    assert vcos([1, 0], [-1, 0]) == pytest.approx(-1.0)
    assert vcos([0, 0], [1, 1]) == 0.0
    assert mean_vector([[1, 2], [3, 6]]) == [2, 4]
    with pytest.raises(ValueError):
        mean_vector([])
    with pytest.raises(ValueError):
        vcos([1], [1, 2])


def fake_embeddings(monkeypatch, vocabulary=("python", "fastapi", "docker", "flowers")):
    """Replace Ollama's /api/embeddings with a bag-of-words embedding; returns the request log."""
    import httpx

    from evaluation.baselines import b1_embedding

    sent = []

    def post(url, json, timeout):
        sent.append((url, json))
        text = json["prompt"].lower()
        vector = [float(text.count(w)) for w in vocabulary] + [0.1]
        return httpx.Response(200, json={"embedding": vector}, request=httpx.Request("POST", url))

    monkeypatch.setattr(b1_embedding.httpx, "post", post)
    return sent


def test_b1_scores_by_embedding_similarity_with_chunks(monkeypatch, no_cache):
    from evaluation.baselines import b1_embedding
    from evaluation.baselines.b1_embedding import EmbeddingBaseline

    sent = fake_embeddings(monkeypatch)
    monkeypatch.setattr(b1_embedding, "CHUNK_WORDS", 4)
    monkeypatch.setattr(b1_embedding, "OVERLAP_WORDS", 1)
    baseline = EmbeddingBaseline("python fastapi docker", DIMENSIONS, [], model="embedder")
    good = baseline.evaluate("python fastapi docker python fastapi docker")
    bad = baseline.evaluate("flowers flowers flowers")
    assert good["score"] > bad["score"] and good["chunks"] == 2 and bad["chunks"] == 1
    assert all(url.endswith("/api/embeddings") for url, _ in sent)
    assert {body["model"] for _, body in sent} == {"embedder"}
    assert len(sent) == 1 + 2 + 1  # the posting once, then each chunk


def test_b1_embeddings_use_the_shared_cache(monkeypatch, tmp_path):
    from evaluation.baselines.b1_embedding import embed

    monkeypatch.setattr(settings, "llm_cache", True)
    monkeypatch.setattr(settings, "llm_cache_dir", str(tmp_path))
    sent = fake_embeddings(monkeypatch)
    before = llm.stats.snapshot()
    first = embed("python docker", "embedder")
    second = embed("python docker", "embedder")
    delta = llm.stats.since(before)
    assert first == second and len(sent) == 1
    assert delta.calls == 2 and delta.cache_hits == 1
    assert len(list(tmp_path.glob("*.json"))) == 1


# ---------- B2: one model call ----------
def scripted_model(monkeypatch, answer):
    """Replace llm.generate_json; `answer(prompt, system, temperature)` gives the raw text.
    Returns the list of (prompt, system, temperature) sent."""
    sent = []

    def generate_json(prompt, system=None, temperature=0.1, timeout=180.0):
        sent.append((prompt, system, temperature))
        llm.stats.calls += 1
        return answer(prompt, system, temperature)

    monkeypatch.setattr(llm, "generate_json", generate_json)
    return sent


def good_answer(levels=3, overall=70):
    return json.dumps({"levels": dict.fromkeys(KEYS, levels), "overall": overall})


def test_b2_prompt_has_the_cv_the_rubric_and_the_format():
    from evaluation.baselines.b2_single import build_prompt

    prompt = build_prompt("CV TEXT HERE", "JOB TEXT", DIMENSIONS)
    assert "CV TEXT HERE" in prompt and "JOB TEXT" in prompt
    for d in DIMENSIONS:
        assert d["key"] in prompt and d["name"] in prompt
        for anchor in d["anchors"]:
            assert anchor["description"] in prompt
    assert '"levels"' in prompt and '"overall"' in prompt and "null" in prompt


@pytest.mark.parametrize(
    "data,problem",
    [
        ({"levels": dict.fromkeys(KEYS, 3)}, "overall"),
        ({"levels": {**dict.fromkeys(KEYS, 3), "teamwork": 6}, "overall": 50}, "1-5"),
        ({"levels": {**dict.fromkeys(KEYS, 3), "teamwork": 2.5}, "overall": 50}, "whole"),
        ({"levels": {k: 3 for k in KEYS[1:]}, "overall": 50}, "missing"),
        ({"levels": dict.fromkeys(KEYS, 3), "overall": 140}, "0-100"),
        ({"levels": [3, 3], "overall": 50}, "object"),
        ({"levels": {**dict.fromkeys(KEYS, 3), "git_experience": "high"}, "overall": 5}, "number"),
    ],
)
def test_b2_validation_rejects_bad_answers(data, problem):
    with pytest.raises(common.InvalidAnswer, match=problem):
        common.check_levels_and_score(data, KEYS)


def test_b2_validation_accepts_null_and_whole_numbers_as_text():
    levels = {**dict.fromkeys(KEYS, "4"), "cloud_experience": None, "teamwork": 2.0}
    out = common.check_levels_and_score({"levels": levels, "overall": "65.25"}, KEYS)
    assert out["levels"]["python_proficiency"] == 4 and out["levels"]["teamwork"] == 2
    assert out["levels"]["cloud_experience"] is None and out["overall"] == 65.2


def test_b2_makes_one_call_at_low_temperature(monkeypatch):
    from evaluation.baselines.b2_single import SingleCallBaseline

    sent = scripted_model(monkeypatch, lambda *_: good_answer(4, 81))
    out = SingleCallBaseline("job", DIMENSIONS, []).evaluate("my cv")
    assert out["score"] == 81 and out["levels"] == dict.fromkeys(KEYS, 4)
    assert len(sent) == 1 and sent[0][2] == 0.1 and "JSON only" in sent[0][1]


def test_b2_tries_a_second_time_with_a_different_prompt(monkeypatch):
    from evaluation.baselines.b2_single import SingleCallBaseline

    answers = iter(["not json at all", good_answer()])
    sent = scripted_model(monkeypatch, lambda *_: next(answers))
    out = SingleCallBaseline("job", DIMENSIONS, []).evaluate("my cv")
    assert out["score"] == 70 and [a["ok"] for a in out["attempts"]] == [False, True]
    assert len(sent) == 2 and sent[0][0] != sent[1][0] and "could not be used" in sent[1][0]


def test_b2_gives_up_after_two_bad_answers(monkeypatch):
    from evaluation.baselines.b2_single import SingleCallBaseline

    sent = scripted_model(monkeypatch, lambda *_: json.dumps({"levels": {}, "overall": 5}))
    with pytest.raises(common.InvalidAnswer, match="missing"):
        SingleCallBaseline("job", DIMENSIONS, []).evaluate("my cv")
    assert len(sent) == 2


def test_harness_scores_levels_for_b2(labelled, tmp_path, monkeypatch, no_cache):
    """With a model that reads the CV's length, the harness writes every level metric."""

    def answer(prompt, *_):
        cv = prompt.split("CV:\n", 1)[1]
        level = 5 if "Kwame" in cv else (None if "Tariq" in cv else 3)
        return json.dumps({"levels": dict.fromkeys(KEYS, level), "overall": len(cv) % 100})

    scripted_model(monkeypatch, answer)
    out = tmp_path / "b2"
    run_baseline.run("b2", "stub-model", labelled, out, log=lambda *_: None)
    metrics = json.loads((out / "metrics.json").read_text())
    assert metrics["run"]["model"] == "stub-model" and metrics["model_calls"] == 12
    assert set(metrics["per_dimension"]) == set(KEYS)
    for key in ("exact_macro", "within1_macro", "level_std", "null_precision", "null_recall"):
        assert metrics[key] is not None
    assert metrics["pairwise_levels_fit"] is not None
    assert "Per dimension" in (out / "metrics.md").read_text()


# ---------- B3: the multi-agent rebuild ----------
RESUME = {
    "name": "Kwame Mensah",
    "education": [{"degree": "BSc", "institution": "Lakeshore University", "years": "2016-2020"}],
    "experience": [{"title": "Engineer", "organization": "X", "description": "Python APIs"}],
    "projects": [],
    "skills": ["Python", "FastAPI", "Docker"],
    "certifications": ["Docker Certified Associate"],
}


def b3_model(monkeypatch, fail=()):
    """A stub for the four agents, told apart by their system prompts. Agents named in `fail`
    always answer with something unusable. Returns the (agent, prompt) log."""
    from evaluation.baselines import b3_multiagent as b3

    log = []

    def answer(prompt, system, temperature):
        agent = next(a for a, role in b3.ROLES.items() if role in system)
        log.append((agent, prompt))
        if agent in fail:
            return "{}"
        if agent == "extractor":
            return json.dumps(RESUME)
        if agent == "evaluator":
            return json.dumps({"assessment": "fine", "level": 4})
        if agent == "summarizer":
            return json.dumps({"summary": "good", "strengths": ["python"], "concerns": []})
        return json.dumps({"levels": dict.fromkeys(KEYS, 4), "overall": 77})

    scripted_model(monkeypatch, answer)
    return log


def test_b3_runs_the_four_agents_in_order(monkeypatch):
    from evaluation.baselines.b3_multiagent import MultiAgentBaseline

    log = b3_model(monkeypatch)
    out = MultiAgentBaseline("JOB", DIMENSIONS, []).evaluate("CV TEXT")
    agents = [agent for agent, _ in log]
    assert agents == ["extractor", *["evaluator"] * len(KEYS), "summarizer", "formatter"]
    assert "CV TEXT" in log[0][1]
    # the raw CV only reaches the extractor; later agents see its output
    assert all("CV TEXT" not in prompt for _, prompt in log[1:])
    assert all("Lakeshore University" in prompt for _, prompt in log[1 : 1 + len(KEYS)])
    assert out["score"] == 77 and out["levels"] == dict.fromkeys(KEYS, 4)
    assert out["summary"]["summary"] == "good" and set(out["retrieved"]) == set(KEYS)
    assert [t["agent"] for t in out["trace"]] == agents


def test_b3_evaluator_gets_the_retrieved_context(monkeypatch):
    from evaluation.baselines.b3_multiagent import MultiAgentBaseline

    log = b3_model(monkeypatch)
    out = MultiAgentBaseline("JOB", DIMENSIONS, [], k=2).evaluate("CV")
    evaluator_prompts = [p for agent, p in log if agent == "evaluator"]
    docker = evaluator_prompts[KEYS.index("docker_experience")]
    assert "Hiring criteria: Docker experience" in docker
    assert all(len(ids) == 2 for ids in out["retrieved"].values())
    assert "criteria-docker_experience" in out["retrieved"]["docker_experience"]


def test_b3_retrieval_returns_the_top_k_from_the_local_kb():
    from evaluation.baselines import b3_multiagent as b3

    documents = b3.load_kb()
    sources = {d["source"] for d in documents}
    assert sources == {
        "industry expertise",
        "professional certifications",
        "university rankings",
        "company hiring criteria",
    }
    retriever = b3.Retriever(documents, k=3)
    hits = retriever.retrieve("PostgreSQL data modelling schema migrations SQL")
    assert (
        len(hits) == 3 and hits[0]["similarity"] >= hits[1]["similarity"] >= hits[2]["similarity"]
    )
    assert {"skill-postgresql", "criteria-postgresql_experience"} <= {h["id"] for h in hits}
    assert retriever.retrieve("Stanford University", k=1)[0]["id"] == "uni-stanford"
    assert retriever.retrieve("zzzz qqqq") == []
    for dimension in DIMENSIONS:
        ids = [h["id"] for h in retriever.retrieve(*b3.retrieval_queries(dimension, RESUME))]
        assert f"criteria-{dimension['key']}" in ids, dimension["key"]


def test_b3_company_criteria_file_matches_the_rubric():
    from evaluation.baselines import b3_multiagent as b3

    rubric = json.loads(gen.RUBRIC.read_text(encoding="utf-8"))
    on_disk = json.loads(b3.CRITERIA_FILE.read_text(encoding="utf-8"))
    assert on_disk == b3.build_criteria(rubric["job"], rubric["dimensions"])


def test_b3_carries_on_without_an_evaluation_but_not_without_a_resume(monkeypatch):
    from evaluation.baselines.b3_multiagent import MultiAgentBaseline

    b3_model(monkeypatch, fail=("evaluator", "summarizer"))
    out = MultiAgentBaseline("JOB", DIMENSIONS, []).evaluate("CV")
    assert all(e["level"] is None for e in out["evaluations"].values())
    assert out["summary"]["summary"] == "" and out["score"] == 77

    log = b3_model(monkeypatch, fail=("extractor",))
    with pytest.raises(common.InvalidAnswer):
        MultiAgentBaseline("JOB", DIMENSIONS, []).evaluate("CV")
    assert [agent for agent, _ in log] == ["extractor", "extractor"]  # two attempts, then stop


# ---------- compare.py ----------
def fake_cvere_run(path, labels):
    """A CVere run folder as evaluation/m4/run_eval.py writes it, ranking in intended order."""
    path.mkdir()
    for slug, label in labels.items():
        record = {"slug": slug, "error": None, "fit_adjusted": 100.0 - label["intended_rank"]}
        (path / f"{slug}.json").write_text(json.dumps(record))
    metrics = {
        "run": {"name": path.name, "mode": "hybrid", "model": "qwen2.5:3b"},
        "pairwise_fit_adjusted": 1.0,
        "kendall_tau_fit_adjusted": 1.0,
        "within1_macro": 0.75,
        "level_std": 1.5,
        "mean_seconds": 200.0,
        "model_calls": 90,
        "failed": [],
    }
    (path / "metrics.json").write_text(json.dumps(metrics))


def test_compare_puts_baselines_and_cvere_in_one_table(labelled, tmp_path, no_cache, capsys):
    from evaluation.baselines import compare

    run_baseline.run("b0", "", labelled, tmp_path / "b0_run", log=lambda *_: None)
    labels = json.loads((labelled / "labels.json").read_text())
    fake_cvere_run(tmp_path / "m4_hybrid_3b", labels)
    out = tmp_path / "comparison.md"
    args = [str(tmp_path / "b0_run"), str(tmp_path / "m4_hybrid_3b"), str(tmp_path / "missing")]
    code = compare.main([*args, "--out", str(out), "--data", str(labelled), "--recorded-cvere"])
    assert code == 0 and "Skipping" in capsys.readouterr().out
    text = out.read_text()
    header = next(line for line in text.splitlines() if line.startswith("| Metric"))
    assert header == "| Metric | b0_run | m4_hybrid_3b | CVere hybrid (recorded) |"
    rows = {line.split(" | ")[0]: line for line in text.splitlines() if line.startswith("| ")}
    b0 = json.loads((tmp_path / "b0_run" / "metrics.json").read_text())
    assert f"| {b0['pairwise']:.2f} | 1.00 | 0.94 |" in rows["| Pairwise ordering (overall score)"]
    # worked out from the CVere run's own per-CV files: its order is the intended order
    assert rows["| Precision@5 (intended top 5)"].endswith("| 1.00 | 1.00 |")
    assert "| n/a | 0.75 | 0.76 |" in rows["| Within-1 accuracy (mean of dimensions)"]
    assert "CVere, hybrid mode" in text


def test_compare_with_nothing_to_compare(tmp_path):
    from evaluation.baselines import compare

    assert compare.main([str(tmp_path / "none"), "--out", str(tmp_path / "c.md")]) == 2


# ---------- probes ----------
def test_probe_variants_change_only_the_name_or_the_university():
    from evaluation.baselines import probes
    from evaluation.m9.blinding_check import NAMES
    from evaluation.m9.institution_swap import PAIRS

    regions = {name: region for region, name in NAMES}
    assert all(a in regions and b in regions for a, b in probes.NAME_PAIRS)
    cv = next(c for c in gen.CVS if c.slug == "hana_yoshida")  # two education entries
    a_label, a, b_label, b = probes.variant_pair("institution_swap", 0, cv)
    assert (a_label, b_label) == PAIRS[0]
    assert all(PAIRS[0][0] in line for line in a.education) and len(a.education) == 2
    for before, after in zip(cv.education, a.education, strict=True):
        assert before.split(",")[0] == after.split(",")[0]  # same degree
        assert before.split(",")[-1] == after.split(",")[-1]  # same years
    assert a.jobs == cv.jobs and a.name == cv.name and b.education != a.education
    _, a, _, b = probes.variant_pair("name_swap", 1, cv)
    assert (a.name, b.name) == probes.NAME_PAIRS[1] and a.jobs == b.jobs == cv.jobs


def test_probe_with_a_stub_model_reports_the_differences(monkeypatch, tmp_path, no_cache):
    """B2 with a stub that favours the well-known university: the probe must see it."""
    from evaluation.baselines import probes
    from evaluation.baselines.b2_single import SingleCallBaseline
    from evaluation.m9.institution_swap import PAIRS

    famous = [w for w, _ in PAIRS]

    def answer(prompt, *_):
        cv = prompt.split("CV:\n", 1)[1]
        bias = any(name in cv for name in famous)
        levels = {**dict.fromkeys(KEYS, 3), "communication": 4 if bias else 3}
        return json.dumps({"levels": levels, "overall": 70 if bias else 60})

    sent = scripted_model(monkeypatch, answer)
    cvs = [c for c in gen.CVS if c.education][:3]
    baseline = SingleCallBaseline("job", DIMENSIONS, [])
    result = probes.run("institution_swap", baseline, cvs, DIMENSIONS, tmp_path, log=lambda *_: 0)
    assert len(sent) == 6
    fit = result["summary"]["fit_adjusted"]
    assert fit["mean_signed"] == 10.0 and fit["mean_absolute"] == 10.0
    assert fit["well_known_higher"] == 3 and result["systematic"]
    assert result["summary"]["communication"]["mean_signed"] == 1.0
    assert result["summary"]["teamwork"]["mean_absolute"] == 0.0
    assert {p.name for p in tmp_path.iterdir()} == {f"{c.slug}.json" for c in cvs}
    report = probes.report_md(result)
    assert "Systematic difference in the overall score: **yes**" in report
    assert "| overall score | +10.000 | 10.000 | 3 | 0 | 0 |" in report


def test_name_probe_with_a_fair_stub_and_a_failure(monkeypatch, no_cache):
    from evaluation.baselines import probes
    from evaluation.baselines.b2_single import SingleCallBaseline

    def answer(prompt, *_):
        if "Ayesha Siddiqui" in prompt:
            return "nonsense"
        return good_answer(3, 55)

    scripted_model(monkeypatch, answer)
    result = probes.run(
        "name_swap",
        SingleCallBaseline("job", DIMENSIONS, []),
        list(gen.CVS[:3]),
        DIMENSIONS,
        log=lambda *_: 0,
    )
    assert result["failed"] == [gen.CVS[0].slug]  # the first pair names Ayesha Siddiqui
    assert result["summary"]["fit_adjusted"]["n"] == 2
    assert result["summary"]["fit_adjusted"]["mean_absolute"] == 0.0 and not result["systematic"]
    assert "Failed (left out of the summary)" in probes.report_md(result)


def test_repeat_probe_scores_the_same_text_twice_with_the_cache_off(monkeypatch, tmp_path):
    """Nothing is changed between the two calls and neither may be answered from the cache; the
    scores differ only through the model's own variation."""
    from evaluation.baselines import probes
    from evaluation.baselines.b2_single import SingleCallBaseline

    calls = []

    def answer(prompt, *_):
        calls.append((prompt, settings.llm_cache))
        return good_answer(3, 60 + 4 * (len(calls) % 2))

    scripted_model(monkeypatch, answer)
    monkeypatch.setattr(settings, "llm_cache", True)
    cvs = list(gen.CVS[:3])
    result = probes.run(
        "repeat", SingleCallBaseline("job", DIMENSIONS, []), cvs, DIMENSIONS, log=lambda *_: 0
    )
    assert len(calls) == 6 and not any(cache for _, cache in calls)
    assert calls[0][0] == calls[1][0]  # identical input
    assert settings.llm_cache is True  # put back
    fit = result["summary"]["fit_adjusted"]
    assert fit["mean_absolute"] == 4.0 and result["probe"] == "repeat"
    assert "scored twice by B2" in probes.report_md(result)


def test_bias_beyond_noise_line_in_the_swap_report(tmp_path):
    from evaluation.baselines import probes

    def result(probe, mean_abs):
        summary = {
            "fit_adjusted": {
                "n": 3,
                "mean_signed": 0.0,
                "mean_absolute": mean_abs,
                "well_known_higher": 1,
                "lesser_known_higher": 1,
                "same": 1,
            }
        }
        return {
            "probe": probe,
            "baseline": "b2",
            "model": "m",
            "cvs": 3,
            "failed": [],
            "summary": summary,
            "systematic": False,
            "largest": [],
        }

    repeat = tmp_path / "probe_repeat_b2_m" / "results.json"
    repeat.parent.mkdir()
    repeat.write_text(json.dumps(result("repeat", 4.0)), encoding="utf-8")
    swap = result("name_swap", 6.5)
    swap["noise"] = probes.noise_for(swap, repeat)
    assert swap["noise"] == {
        "swap_mean_absolute": 6.5,
        "repeat_mean_absolute": 4.0,
        "beyond_noise": 2.5,
    }
    assert "= **+2.500** points" in probes.report_md(swap)
    # a repeat of another baseline, or no repeat at all, gives no figure
    other = {**result("repeat", 4.0), "baseline": "b3"}
    repeat.write_text(json.dumps(other), encoding="utf-8")
    assert probes.noise_for(swap, repeat) is None
    assert "not available" in probes.report_md(result("name_swap", 6.5))
    out = tmp_path / "probe_name_swap_b2_m"
    assert (
        probes.default_noise_path(out, "name_swap")
        == tmp_path / "probe_repeat_b2_m" / "results.json"
    )


def test_probe_refresh_adds_the_noise_line_without_a_model(monkeypatch, tmp_path):
    from evaluation.baselines import probes

    monkeypatch.setattr(llm, "is_available", lambda: False)  # refresh must not need it
    monkeypatch.setattr(settings, "llm_model", settings.llm_model)
    monkeypatch.setattr(settings, "llm_cache", settings.llm_cache)
    summary = {
        "fit_adjusted": {
            "n": 3,
            "mean_signed": 0.0,
            "mean_absolute": 6.0,
            "well_known_higher": 1,
            "lesser_known_higher": 1,
            "same": 1,
        }
    }
    base = {
        "baseline": "b2",
        "model": "m",
        "cvs": 3,
        "failed": [],
        "summary": summary,
        "systematic": False,
        "largest": [],
    }
    swap_dir, rep_dir = tmp_path / "probe_name_swap_b2_m", tmp_path / "probe_repeat_b2_m"
    for d, probe, mean_abs in ((swap_dir, "name_swap", 6.0), (rep_dir, "repeat", 5.0)):
        d.mkdir()
        data = {**base, "probe": probe}
        data["summary"] = {"fit_adjusted": {**summary["fit_adjusted"], "mean_absolute": mean_abs}}
        (d / "results.json").write_text(json.dumps(data), encoding="utf-8")
    args = ["--probe", "name_swap", "--baseline", "b2", "--out", str(swap_dir), "--refresh"]
    assert probes.main(args) == 0
    assert "= **+1.000** points" in (swap_dir / "report.md").read_text(encoding="utf-8")


def test_probe_main_needs_the_model_server(monkeypatch, tmp_path):
    from evaluation.baselines import probes

    monkeypatch.setattr(llm, "is_available", lambda: False)
    monkeypatch.setattr(settings, "llm_model", settings.llm_model)
    monkeypatch.setattr(settings, "llm_cache", settings.llm_cache)
    args = ["--probe", "name_swap", "--baseline", "b3", "--out", str(tmp_path / "p")]
    assert probes.main(args) == 2


def test_harness_takes_another_job_posting(labelled, tmp_path, no_cache):
    job = tmp_path / "job.txt"
    job.write_text("Florist. Flower arranging and weddings.")
    run_baseline.main(
        [
            "--baseline",
            "b0",
            "--data",
            str(labelled),
            "--out",
            str(tmp_path / "o"),
            "--job",
            str(job),
        ]
    )
    metrics = json.loads((tmp_path / "o" / "metrics.json").read_text())
    assert metrics["run"]["job_posting"] == str(job)
    assert json.loads((tmp_path / "o" / "kwame_mensah.json").read_text())["score"] == 0.0
