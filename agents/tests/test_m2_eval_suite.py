"""Offline unit tests for Stage 4 M2 O*NET/ESCO evaluation suite."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from agents import llm as agents_llm
from agents.rubric.schema import GENERIC_ANCHORS, Dimension, RubricDraft, ScoringAnchor
from evaluation.m2 import eval_scraped_onet, run_ablation, run_eval
from evaluation.m2.onet_esco_standards import (
    detect_jd_competencies,
    dimension_matches_competency,
    evaluate_rubric_quality,
    is_dimension_grounded,
    is_soft_skill_dimension,
    phrase_in_text,
    resolve_role_standard,
)


def _make_dim(
    key: str,
    name: str,
    description: str,
    *,
    weight: float = 0.25,
    must_have: bool = False,
    evidence_sources: list[str] | None = None,
) -> Dimension:
    return Dimension(
        key=key,
        name=name,
        description=description,
        weight=weight,
        must_have=must_have,
        evidence_sources=evidence_sources or ["cv"],
        anchors=[ScoringAnchor(level=lvl, description=GENERIC_ANCHORS[lvl]) for lvl in range(1, 6)],
    )


def _valid_llm_rubric_json(title: str) -> str:
    payload = {
        "dimensions": [
            {
                "key": "python_and_backend_apis",
                "name": "Python & Backend APIs",
                "description": f"Evaluates Python and REST API engineering for {title}.",
                "weight": 0.35,
                "must_have": True,
                "evidence_sources": ["cv", "code_repos"],
                "anchors": [
                    {"level": 1, "description": "No Python or API delivery evidence."},
                    {"level": 2, "description": "Built 1 small script without production tests."},
                    {"level": 3, "description": "Maintained backend REST APIs for 1+ years."},
                    {
                        "level": 4,
                        "description": "Architected 3+ years of tested APIs in repositories.",
                    },
                    {
                        "level": 5,
                        "description": (
                            "Led production distributed services for 5+ years with CI/CD."
                        ),
                    },
                ],
            },
            {
                "key": "databases_and_sql",
                "name": "Databases & PostgreSQL",
                "description": "Assesses relational schema design and SQL query tuning.",
                "weight": 0.35,
                "must_have": True,
                "evidence_sources": ["cv", "code_repos"],
                "anchors": [
                    {"level": 1, "description": "No database schema work evidenced."},
                    {"level": 2, "description": "Basic SQL queries in coursework."},
                    {"level": 3, "description": "Designed PostgreSQL tables for 1+ project."},
                    {"level": 4, "description": "Deployed and tuned PostgreSQL schemas in prod."},
                    {
                        "level": 5,
                        "description": (
                            "Architected high-throughput storage clusters over 4+ years."
                        ),
                    },
                ],
            },
            {
                "key": "cloud_and_kubernetes",
                "name": "Cloud & Kubernetes Deployment",
                "description": "Verifies Docker, Kubernetes, and CI/CD delivery on AWS.",
                "weight": 0.30,
                "must_have": False,
                "evidence_sources": ["cv", "code_repos", "publications", "interview"],
                "anchors": [
                    {"level": 1, "description": "No container or cloud deployment history."},
                    {"level": 2, "description": "Built local Docker images in a project."},
                    {"level": 3, "description": "Deployed services with CI/CD pipelines."},
                    {"level": 4, "description": "Maintained Kubernetes clusters on AWS."},
                    {
                        "level": 5,
                        "description": "Architected multi-region clusters with Terraform IaC.",
                    },
                ],
            },
        ],
        "notes": [],
        "warnings": [],
    }
    return json.dumps(payload)


def test_semantic_competency_matching_covers_dynamic_keys_and_word_boundaries():
    assert phrase_in_text("go", "Python or Go skills") is True
    assert phrase_in_text("go", "Google algorithms and good code") is False
    assert phrase_in_text("ai", "Modern AI and LLM systems") is True
    assert phrase_in_text("ai", "Maintain email training pipelines") is False

    cases = [
        (
            _make_dim(
                "python_or_go_skills",
                "Python Or Go Skills",
                "Assesses minimum requirement: Python or Go skills.",
            ),
            "programming_languages",
        ),
        (
            _make_dim(
                "rest_api_design_and_postgresql",
                "REST API Design And PostgreSQL",
                "Assesses minimum requirement: REST API design and PostgreSQL.",
            ),
            "api_architecture",
        ),
        (
            _make_dim(
                "rest_api_design_and_postgresql",
                "REST API Design And PostgreSQL",
                "Assesses minimum requirement: REST API design and PostgreSQL.",
            ),
            "databases_storage",
        ),
        (
            _make_dim(
                "kubernetes_and_docker",
                "Kubernetes And Docker",
                "Assesses minimum requirement: Kubernetes and Docker.",
            ),
            "containers_orchestration",
        ),
        (
            _make_dim(
                "aws_or_gcp_in_production",
                "AWS Or GCP In Production",
                "Assesses minimum requirement: AWS or GCP in production.",
            ),
            "cloud_infrastructure",
        ),
        (
            _make_dim(
                "teaching_experience_at_university_level",
                "Teaching Experience At University Level",
                "Assesses university lecture and course delivery.",
            ),
            "teaching_pedagogy",
        ),
    ]
    for dim, expected_comp in cases:
        assert dimension_matches_competency(dim, expected_comp) is True


def test_jd_conditioned_onet_detection_and_evidence_alignment():
    acad_jd = (
        "Tenure-track Assistant Professor in Computer Science. Required: PhD in CS, "
        "strong publication record in IEEE or ACM conferences, undergraduate teaching, "
        "and ability to attract external grant funding."
    )
    acad_profile = detect_jd_competencies(
        acad_jd, "Assistant Professor (Computer Science)", title="Assistant Professor"
    )
    assert acad_profile.onet_code == "25-1021.00"
    assert "teaching_pedagogy" in acad_profile.mentioned_competencies
    assert "research_publications" in acad_profile.mentioned_competencies
    assert "academic_qualifications" in acad_profile.mentioned_competencies
    assert "publications" in acad_profile.expected_evidence_sources

    devops_jd = (
        "Senior DevOps Engineer. Must have Kubernetes, Docker, AWS, Terraform IaC, "
        "CI/CD pipelines with GitHub Actions, and Prometheus monitoring."
    )
    devops_profile = detect_jd_competencies(
        devops_jd, "DevOps Engineer", title="Senior DevOps Engineer"
    )
    assert devops_profile.onet_code == "15-1244.00"
    assert "cloud_infrastructure" in devops_profile.mentioned_competencies
    assert "containers_orchestration" in devops_profile.mentioned_competencies
    assert "infrastructure_as_code" in devops_profile.mentioned_competencies
    assert "code_repos" in devops_profile.expected_evidence_sources


def test_is_dimension_grounded_rejects_boilerplate_and_accepts_jd_requirements():
    jd_text = (
        "Senior Software Engineer. 5+ years of experience with distributed systems "
        "and TS/SCI clearance required. Base salary $180,000. About the role."
    )
    valid_exp = _make_dim(
        "relevant_experience_5_years",
        "Relevant Experience (5+ Years)",
        "Evaluates relevant work tenure and delivery history.",
    )
    valid_clearance = _make_dim(
        "active_ts_sci_clearance",
        "Active TS/SCI Clearance",
        "Verifies active TS/SCI security clearance for distributed systems.",
    )
    salary_fluff = _make_dim(
        "the_pay_offered",
        "The Pay Offered",
        "Evaluates pay transparency salary range for the role.",
    )
    heading_fluff = _make_dim(
        "about_the_role",
        "About The Role",
        "Evaluates role capability: About the role.",
    )

    assert is_dimension_grounded(valid_exp, ["programming_languages"], jd_text=jd_text) is True
    assert (
        is_dimension_grounded(valid_clearance, ["programming_languages"], jd_text=jd_text) is True
    )
    assert is_dimension_grounded(salary_fluff, ["programming_languages"], jd_text=jd_text) is False
    assert is_dimension_grounded(heading_fluff, ["programming_languages"], jd_text=jd_text) is False


def test_evaluate_rubric_quality_detects_soft_skill_must_have_and_balance():
    draft = RubricDraft(
        dimensions=[
            _make_dim(
                "communication_skills",
                "Communication Skills",
                "Verbal and written communication.",
                weight=0.5,
                must_have=True,
            ),
            _make_dim(
                "python_coding",
                "Python Coding",
                "Python software engineering.",
                weight=0.25,
                must_have=True,
                evidence_sources=["cv", "code_repos"],
            ),
            _make_dim(
                "sql_storage",
                "SQL Storage",
                "PostgreSQL database design.",
                weight=0.25,
                must_have=False,
                evidence_sources=["cv", "code_repos"],
            ),
        ],
        warnings=[],
        source="llm",
    )
    q = evaluate_rubric_quality(draft, expected_sources=["cv", "code_repos"])
    assert q["dim_count_valid"] is True
    assert q["weight_sum_ok"] is True
    assert q["weight_balanced"] is False
    assert q["soft_skill_must_have_violations"] == 1
    assert q["evidence_source_aligned"] is True
    assert q["is_llm_source"] is True


def test_run_eval_fallback_limit_and_jd_ids(tmp_path: Path):
    out_limit = tmp_path / "m2_limit"
    agg_limit = run_eval.run(mode="fallback", limit=3, out_dir=out_limit)
    assert agg_limit["n_jds"] == 3
    assert agg_limit["n_errors"] == 0
    assert agg_limit["dim_count_valid_pct"] == 1.0
    assert agg_limit["weight_sum_valid_pct"] == 1.0
    assert agg_limit["weight_balanced_pct"] == 1.0
    assert agg_limit["soft_skill_must_have_violations"] == 0
    assert agg_limit["llm_success_rate"] == 0.0
    assert (out_limit / "metrics.json").is_file()
    assert (out_limit / "per_jd.json").is_file()
    assert (out_limit / "metrics.md").is_file()

    out_ids = tmp_path / "m2_ids"
    agg_ids = run_eval.run(
        mode="fallback",
        jd_ids=["jd_backend_engineer", "jd_ml_engineer"],
        out_dir=out_ids,
    )
    assert agg_ids["n_jds"] == 2
    assert agg_ids["coverage_recall"] >= 0.8
    per_jd = json.loads((out_ids / "per_jd.json").read_text(encoding="utf-8"))
    assert [row["jd_id"] for row in per_jd] == ["jd_backend_engineer", "jd_ml_engineer"]


def test_eval_scraped_onet_stratified_sampler_and_eeo_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    jsonl_path = tmp_path / "scraped.jsonl"
    eeo_footer = (
        "\n\nEqual Opportunity Employer\n"
        "We are an equal opportunity employer and value diversity. "
        "We do not discriminate on the basis of race, religion, gender, age, or disability."
    )
    records = [
        {
            "job": {
                "original_title": "Backend Software Engineer",
                "company": "Acme",
                "description_text": (
                    "Build scalable Python REST APIs and PostgreSQL schemas. "
                    "Requirements:\n- 3+ years Python and SQL\n- Docker and Kubernetes\n"
                    "- Unit testing and CI/CD pipelines." + (" " * 180) + eeo_footer
                ),
            },
            "classification": {"role": "Software Engineer", "match_confidence": "high"},
            "integrity": {"source_record_id": "swe_high_1"},
        },
        {
            "job": {
                "original_title": "Broad Software Engineer",
                "company": "Acme",
                "description_text": "Python and SQL backend role. " + ("x " * 200),
            },
            "classification": {"role": "Software Engineer", "match_confidence": "broad"},
            "integrity": {"source_record_id": "swe_broad_1"},
        },
        {
            "job": {
                "original_title": "Short Software Engineer",
                "company": "Acme",
                "description_text": "Too short.",
            },
            "classification": {"role": "Software Engineer", "match_confidence": "high"},
            "integrity": {"source_record_id": "swe_short_1"},
        },
        {
            "job": {
                "original_title": "Assistant Professor in Computer Science",
                "company": "State Univ",
                "description_text": (
                    "Teach undergraduate courses in computer science, publish peer-reviewed "
                    "papers in IEEE/ACM venues, mentor PhD students, and attract grant funding. "
                    "PhD in Computer Science required. " + ("x " * 160)
                ),
            },
            "classification": {
                "role": "Assistant Professor (Computer Science)",
                "match_confidence": "high",
            },
            "integrity": {"source_record_id": "acad_high_1"},
        },
    ]
    jsonl_path.write_text("\n".join(json.dumps(r) for r in records), encoding="utf-8")

    sampled = eval_scraped_onet.sample_scraped_jds(jsonl_path, per_role=1, seed=42, min_chars=250)
    assert len(sampled) == 2
    ids = {r["integrity"]["source_record_id"] for r in sampled}
    assert ids == {"swe_high_1", "acad_high_1"}

    out_fb = tmp_path / "scraped_fb"
    agg_fb = eval_scraped_onet.run(
        mode="fallback",
        per_role=1,
        seed=42,
        min_chars=250,
        jsonl_path=jsonl_path,
        out_dir=out_fb,
    )
    assert agg_fb["n_jds"] == 2
    assert agg_fb["rubric_fairness_warning_rate"] == 0.0
    assert agg_fb["posting_eeo_warning_rate"] == 0.0
    assert agg_fb["eeo_false_positive_rate"] == 0.0
    assert agg_fb["raw_posting_eeo_warning_rate"] == 0.5
    assert agg_fb["llm_success_rate"] == 0.0
    assert (out_fb / "metrics.json").is_file()
    assert (out_fb / "per_jd.json").is_file()
    assert (out_fb / "metrics.md").is_file()

    # Mock LLM mode (Stage 2 parser falls back to rule parser; Stage 3B gets valid rubric JSON)
    def fake_generate_json(prompt: str, system: str | None = None, **_kw) -> str:
        if system and "rubric" in system.lower():
            return _valid_llm_rubric_json("Software Engineer")
        raise ConnectionRefusedError("Use deterministic Stage 2 parser in unit test")

    monkeypatch.setattr(agents_llm, "generate_json", fake_generate_json)
    out_llm = tmp_path / "scraped_llm"
    agg_llm = eval_scraped_onet.run(
        mode="llm",
        per_role=1,
        seed=42,
        min_chars=250,
        jsonl_path=jsonl_path,
        out_dir=out_llm,
    )
    assert agg_llm["n_jds"] == 2
    assert agg_llm["llm_success_rate"] == 1.0
    assert agg_llm["eeo_false_positive_rate"] == 0.0


def test_llm_override_restores_agents_llm_generate_json(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    orig = agents_llm.generate_json

    def boom_post(*_a, **_kw):
        raise RuntimeError("offline during unit test")

    monkeypatch.setattr("agents.llm.httpx.post", boom_post)

    # run_eval with explicit --model override restores agents.llm.generate_json
    agg = run_eval.run(
        mode="llm",
        jd_ids=["jd_backend_engineer"],
        model="custom-model:latest",
        base_url="http://127.0.0.1:11434",
    )
    assert agents_llm.generate_json is orig
    assert agg["n_jds"] == 1
    assert agg["llm_success_rate"] == 0.0

    # eval_scraped_onet with explicit --model override restores agents.llm.generate_json
    jsonl_path = tmp_path / "one.jsonl"
    jsonl_path.write_text(
        json.dumps(
            {
                "job": {
                    "original_title": "DevOps Engineer",
                    "company": "Acme",
                    "description_text": (
                        "Manage Kubernetes, Docker, AWS, Terraform, and CI/CD pipelines. "
                        + ("x " * 180)
                    ),
                },
                "classification": {"role": "DevOps Engineer", "match_confidence": "high"},
                "integrity": {"source_record_id": "devops_1"},
            }
        ),
        encoding="utf-8",
    )
    agg_s = eval_scraped_onet.run(
        mode="llm",
        per_role=1,
        min_chars=200,
        jsonl_path=jsonl_path,
        model="custom-model:latest",
        base_url="http://127.0.0.1:11434",
    )
    assert agents_llm.generate_json is orig
    assert agg_s["n_jds"] == 1
    assert agg_s["llm_success_rate"] == 0.0


def test_groundedness_rejects_curly_apostrophe_and_extended_boilerplate():
    jd_text = (
        "Senior Software Engineer. 5+ years of work experience required. "
        "We offer 401k matching, health insurance, dental, vision, unlimited PTO, "
        "and a pre-employment background check and drug test. No third-party recruiters; "
        "apply online. Equal opportunity employer valuing diversity and inclusion."
    )
    boilerplate_dims = [
        _make_dim(
            "we_re_looking_for_someone_who",
            "We\u2019re Looking For Someone Who",
            "Evaluates role capability: We\u2019re looking for someone who meets requirements.",
        ),
        _make_dim(
            "we_re_looking_for_an_engineer",
            "We\u2019re Looking For An Engineer",
            "Evaluates role capability: We\u2019re looking for an engineer who is passionate.",
        ),
        _make_dim(
            "the_pay_offered",
            "The Pay Offered",
            (
                "Evaluates role capability: The pay offered depends on the "
                "candidate's work experience."
            ),
        ),
        _make_dim(
            "your_base_salary_will_be",
            "Your Base Salary Will Be",
            "Your base salary will be determined based on location and experience.",
        ),
        _make_dim(
            "be_successful_in_this_role",
            "Be Successful In This Role",
            "To be successful in this role, you bring skills and experience.",
        ),
        _make_dim(
            "benefits_and_perks",
            "Benefits And Perks",
            "Evaluates 401k matching, health insurance, dental, vision, and unlimited PTO.",
        ),
        _make_dim(
            "background_check",
            "Background Check",
            "Verifies passing pre-employment background check and drug test.",
        ),
        _make_dim(
            "company_culture_values",
            "Company Culture Values",
            "Evaluates alignment with diversity, inclusion, and cross-functional teams.",
        ),
        _make_dim(
            "application_logistics",
            "Application Logistics",
            "No third-party recruiters; apply online with resume.",
        ),
    ]
    allowed = ["programming_languages", "api_architecture", "experience_tenure"]
    for dim in boilerplate_dims:
        assert is_dimension_grounded(dim, allowed, jd_text=jd_text) is False, dim.key


def test_soft_skill_language_exemption_only_applies_to_communication():
    teamwork_en = _make_dim(
        "teamwork_and_english",
        "Teamwork and English",
        "Collaboration and fluent English.",
        must_have=True,
    )
    collab_lang = _make_dim(
        "collaboration_and_language",
        "Collaboration and Language",
        "Team collaboration and language fluency.",
        must_have=True,
    )
    english_only = _make_dim(
        "english_proficiency",
        "English Proficiency",
        "Fluent English proficiency.",
        must_have=True,
    )
    english_comm = _make_dim(
        "english_communication",
        "English Communication",
        "Clear written and spoken English communication.",
        must_have=True,
    )
    inter_service_comm = _make_dim(
        "inter_service_communication",
        "Inter-Service Communication",
        "gRPC and REST inter-service communication.",
        must_have=True,
    )

    assert is_soft_skill_dimension(teamwork_en) is True
    assert is_soft_skill_dimension(collab_lang) is True
    assert is_soft_skill_dimension(english_only) is False
    assert is_soft_skill_dimension(english_comm) is False
    assert is_soft_skill_dimension(inter_service_comm) is False


def test_phrase_matching_precision_and_cpp_version_digits():
    assert phrase_in_text("c++", "Experience with C++17 and C++20 templates") is True
    assert phrase_in_text("c#", "Experience with C#12 and .NET") is True
    assert phrase_in_text("go", "On-the-go mobile debugging") is False
    assert phrase_in_text("go", "Backend services in Go/Golang") is True

    false_pairs = [
        (
            _make_dim(
                "drug_test_compliance",
                "Drug Test Compliance",
                "Pre-employment drug test compliance.",
            ),
            "testing_code_quality",
        ),
        (
            _make_dim(
                "gender_identity_eeo",
                "Gender Identity EEO",
                "Equal opportunity across gender identity.",
            ),
            "security_networking",
        ),
        (
            _make_dim(
                "press_release_writing",
                "Press Release Writing",
                "Draft external press release announcements.",
            ),
            "ci_cd_automation",
        ),
        (
            _make_dim(
                "package_delivery_logistics",
                "Package Delivery Logistics",
                "Coordinate physical parcel delivery.",
            ),
            "teaching_pedagogy",
        ),
        (
            _make_dim(
                "python_module_loading",
                "Python Module Loading",
                "Dynamic Python module imports.",
            ),
            "curriculum_development",
        ),
        (
            _make_dim(
                "vector_graphics",
                "Vector Graphics",
                "SVG vector graphics illustration.",
            ),
            "databases_storage",
        ),
        (
            _make_dim(
                "food_service_hospitality",
                "Food Service Hospitality",
                "Manage restaurant food service operations.",
            ),
            "api_architecture",
        ),
        (
            _make_dim(
                "model_deployment_fastapi",
                "Model Deployment FastAPI",
                "Deploy inference endpoints with FastAPI.",
            ),
            "model_training_evaluation",
        ),
    ]
    for dim, comp in false_pairs:
        assert dimension_matches_competency(dim, comp) is False, (dim.key, comp)

    cpp_dim = _make_dim(
        "modern_cpp_systems",
        "Modern C++17 Systems",
        "Low-latency C++17 and C++20 development.",
    )
    assert dimension_matches_competency(cpp_dim, "programming_languages") is True


def test_run_eval_empty_aggregate_unmatched_jd_ids_and_markdown_escaping():
    empty_agg = run_eval.compute_aggregate([], mode="llm")
    assert empty_agg["mode"] == "llm"
    assert empty_agg["model"]
    assert empty_agg["n_jds"] == 0
    assert empty_agg["n_errors"] == 0
    for key in (
        "coverage_recall",
        "precision_groundedness",
        "f1_coverage_precision",
        "must_have_f1",
        "evidence_source_alignment_rate",
        "anchor_observability",
        "dim_count_valid_pct",
        "weight_sum_valid_pct",
        "weight_balanced_pct",
        "soft_skill_must_have_violations",
        "eeo_false_positive_rate",
        "llm_success_rate",
        "by_domain",
    ):
        assert key in empty_agg

    with pytest.raises(ValueError, match="matched"):
        run_eval.run(mode="fallback", jd_ids=["does_not_exist_123"])

    m = run_eval.DimensionMetrics(
        jd_id="jd_pipe|id",
        domain="software",
        source="fallback",
        error="line1\npipe | error",
    )
    md = run_eval.render_markdown(empty_agg, [m], "fallback")
    assert r"jd_pipe\|id" in md
    assert r"line1 pipe \| error" in md

    scraped_res = eval_scraped_onet.ScrapedJDEvalResult(
        record_id="rec1",
        role="Software Engineer",
        onet_code="15-1252.00",
        esco_code="2512",
        title="Backend | Engineer\nRemote",
        company="Acme",
        match_confidence="high",
        error="bad\n| error",
    )
    scraped_agg = eval_scraped_onet.compute_aggregate(
        [scraped_res], mode="fallback", model="m", seed=42, per_role=1
    )
    scraped_md = eval_scraped_onet.render_markdown(scraped_agg, [scraped_res])
    assert r"Backend \| Engineer Remote" in scraped_md
    assert r"bad \| error" in scraped_md


def test_non_tech_role_standards_and_ablation_dataset():
    assert resolve_role_standard("healthcare").onet_code == "29-1141.00"
    assert resolve_role_standard("logistics").onet_code == "13-1081.00"
    assert resolve_role_standard("reception").onet_code == "43-4171.00"
    assert resolve_role_standard("sparse").onet_code == "00-0000.00"

    fixture_only = run_ablation.load_ablation_dataset(jsonl_path=None)
    assert len(fixture_only) == 9
    limited = run_ablation.load_ablation_dataset(jsonl_path=None, limit=4)
    assert len(limited) == 4
    assert len({item["role"] for item in limited}) == 4

    if run_ablation.DEFAULT_JSONL_PATH.is_file():
        full = run_ablation.load_ablation_dataset()
        assert len(full) == 30
        assert sum(1 for item in full if item["origin"] == "scraped") == 21
        assert sum(1 for item in full if item["origin"] == "fixture") == 9


def test_run_ablation_fake_ollama_checkpoint_resume(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    out_dir = tmp_path / "ablation"
    report = run_ablation.run_ablation(
        arms=("A", "B", "C", "D", "E"),
        runs=2,
        limit=4,
        jsonl_path=None,
        out_dir=out_dir,
        use_fake_ollama=True,
    )
    assert report["n_jds"] == 4
    assert (out_dir / "checkpoints.jsonl").is_file()
    assert (out_dir / "metrics.json").is_file()
    assert (out_dir / "metrics.md").is_file()

    # Arm A runs 1x per JD (4), Arms B..E run 2x per JD (8 each) = 36 total trials
    ckpt_lines = (out_dir / "checkpoints.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(ckpt_lines) == 36
    assert report["arms"]["E"]["sparse_recall_expected"] == 1.0
    assert report["arms"]["E"]["sparse_false_positive_rate"] == 0.0
    assert report["arms"]["C"]["avg_llm_calls"] > 0

    # --resume should skip all completed trials without making new generate_json calls
    def fail_eval(*_a, **_kw):
        raise AssertionError("Completed trial should have been loaded from checkpoint")

    monkeypatch.setattr(run_ablation, "evaluate_single_trial", fail_eval)
    resumed = run_ablation.run_ablation(
        arms=("A", "B", "C", "D", "E"),
        runs=2,
        limit=4,
        jsonl_path=None,
        out_dir=out_dir,
        resume=True,
        use_fake_ollama=True,
    )
    assert resumed["arms"]["D"]["n_trials"] == 8


def test_compute_recruiter_edit_proxy():
    d1 = _make_dim("python_apis", "Python APIs", "Builds REST APIs.", weight=0.4).model_dump()
    d2 = _make_dim("sql_schemas", "SQL Schemas", "Designs PostgreSQL.", weight=0.3).model_dump()
    d3 = _make_dim("ci_testing", "CI Testing", "Writes integration tests.", weight=0.3).model_dump()

    identical = run_ablation.compute_recruiter_edit_proxy([d1, d2, d3], [d1, d2, d3])
    assert identical["edit_rate"] == 0.0
    assert identical["unchanged_keys"] == ["ci_testing", "python_apis", "sql_schemas"]

    d2_edited = {**d2, "weight": 0.4}
    d4_added = _make_dim("docker_ops", "Docker Ops", "Runs containers.", weight=0.2).model_dump()
    changed = run_ablation.compute_recruiter_edit_proxy([d1, d2, d3], [d1, d2_edited, d4_added])
    assert changed["added_keys"] == ["docker_ops"]
    assert changed["removed_keys"] == ["ci_testing"]
    assert changed["edited_keys"] == ["sql_schemas"]
    assert changed["unchanged_keys"] == ["python_apis"]
    assert changed["edit_rate"] == 0.75

