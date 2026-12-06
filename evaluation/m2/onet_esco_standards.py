"""O*NET-SOC & ESCO competency standards and quality/fairness evaluators for Stage 4 M2.

All occupational taxonomies, semantic competency lexicons, JD-conditioned detection,
and scraped-role evaluation logic live strictly inside `evaluation/m2/` to preserve
complete separation from the role-agnostic rubric generator in `agents/rubric/`.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from agents.rubric.lint import FAIRNESS_PREFIX, MAX_MUST_HAVE, MAX_WEIGHT, POSTING_PREFIX
from agents.rubric.quality import (
    _OBSERVABLE_PATTERNS as _OBSERVABLE_PATTERNS,
)
from agents.rubric.quality import (
    _VAGUE_PATTERNS as _VAGUE_PATTERNS,
)
from agents.rubric.quality import (
    score_anchor_observability as score_anchor_observability,
)
from agents.rubric.schema import MAX_DIMENSIONS, MIN_DIMENSIONS, Dimension, RubricDraft

_SOFT_SKILL_TERMS: tuple[str, ...] = (
    "communication",
    "teamwork",
    "collaboration",
    "attitude",
    "soft_skill",
    "interpersonal",
    "team_player",
    "self_motivated",
)

_LANGUAGE_EXEMPT_TERMS: frozenset[str] = frozenset(
    {
        "english",
        "spanish",
        "french",
        "german",
        "mandarin",
        "arabic",
        "bilingual",
        "language",
        "fluency",
    }
)

_TECH_COMM_CONTEXT: frozenset[str] = frozenset(
    {
        "data",
        "network",
        "networks",
        "wireless",
        "radio",
        "satellite",
        "serial",
        "ipc",
        "protocol",
        "protocols",
        "microservice",
        "microservices",
        "interservice",
        "telecom",
        "telecommunications",
    }
)

_TECH_SERVICE_COMM_RE = re.compile(
    r"(?:^|_)(?:inter_service|micro_services?|service_to_service|service_mesh|web_services?)(?:_|$)"
)


def _normalize_quotes(text: str) -> str:
    return (
        text.replace("\u2019", "'")
        .replace("\u2018", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
    )


_BOILERPLATE_DIM_RE = re.compile(
    r"\b(?:about\s+the\s+role|what\s+you(?:'ll|\s+will|\s+ll)\s+be\s+doing|"
    r"(?:we(?:'re|\s+are|\s+re)|[a-z0-9]+\s+is)\s+(?:looking\s+for|seeking|hiring)\s+"
    r"(?:someone|an\s+(?:exceptional\s+|outstanding\s+)?engineer|to\s+appoint)|"
    r"if\s+you\s+meet\s+these\s+requirements|required\s+skills\s+and\s+experience|"
    r"essential\s+criteria|pay\s+transparency|base\s+salary|salary|pay\s+offered|"
    r"fortune\s+500|job\s+category|equal\s+opportunity|legal\s+requirements|"
    r"be\s+successful\s+in\s+this\s+role|the\s+appointment\s+forms\s+part|"
    r"we\s+welcome\s+applications|get\s+the\s+best\s+candidate|"
    r"benefits\s+(?:and\s+)?perks|benefits\s+package|compensation\s+(?:and\s+)?(?:benefits|package)|"
    r"401\s*k|health\s+insurance|dental(?:\s+and\s+vision|,?\s*vision|\s+insurance)|"
    r"vision\s+insurance|unlimited\s+pto|paid\s+time\s+off|"
    r"background\s+checks?|drug\s+tests?|drug\s+screening|pre[- ]employment\s+screening|"
    r"company\s+culture(?:\s+values)?|culture\s+(?:and\s+)?values|"
    r"diversity(?:,?\s*(?:and\s+)?inclusion|\s+equity)|eeo|"
    r"application\s+logistics|third[- ]party\s+recruiters?|apply\s+online|how\s+to\s+apply)\b",
    re.IGNORECASE,
)

_STOPWORDS: frozenset[str] = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "can",
        "for",
        "from",
        "has",
        "have",
        "in",
        "into",
        "is",
        "it",
        "its",
        "of",
        "on",
        "or",
        "our",
        "that",
        "the",
        "their",
        "this",
        "to",
        "we",
        "will",
        "with",
        "you",
        "your",
        "role",
        "position",
        "candidate",
        "candidates",
        "team",
        "teams",
        "work",
        "working",
        "experience",
        "skills",
        "skill",
        "ability",
        "strong",
        "using",
        "across",
        "including",
        "related",
        "field",
        "equivalent",
        "other",
        "such",
        "well",
        "must",
        "should",
        "required",
        "preferred",
        "minimum",
        "evaluates",
        "assesses",
        "verifies",
        "capability",
        "requirement",
        "responsibility",
        "execution",
        "delivery",
        "history",
        "tenure",
        "relevant",
        "core",
        "someone",
        "who",
        "meet",
        "these",
        "requirements",
        "looking",
    }
)

_REQUIRED_CONTEXT_RE = re.compile(
    r"\b(?:required|must|essential|mandatory|minimum|at\s+least|"
    r"qualifications?|requirements?|prerequisite)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class CompetencyCluster:
    """Public O*NET/ESCO competency definition with semantic matching lexicons."""

    competency_id: str
    onet_code: str
    esco_label: str
    match_phrases: tuple[str, ...]
    jd_cues: tuple[str, ...]
    evidence_sources: tuple[str, ...] = ("cv",)


@dataclass(frozen=True)
class RoleStandard:
    """Occupational standard mapping a Computing role to O*NET-SOC & ESCO."""

    role_name: str
    onet_code: str
    onet_title: str
    esco_code: str
    esco_label: str
    core_competencies: tuple[str, ...]
    default_evidence_sources: tuple[str, ...]


@dataclass(frozen=True)
class JDCompetencyProfile:
    """JD-conditioned O*NET/ESCO competency expectations for one job description."""

    role_name: str
    onet_code: str
    esco_code: str
    mentioned_competencies: tuple[str, ...]
    expected_must_haves: tuple[str, ...]
    expected_evidence_sources: tuple[str, ...]


COMPETENCY_CLUSTERS: dict[str, CompetencyCluster] = {
    "teaching_pedagogy": CompetencyCluster(
        competency_id="teaching_pedagogy",
        onet_code="25-1021.00",
        esco_label="Higher education teaching",
        match_phrases=(
            "teach",
            "teaching",
            "teaches",
            "lecturer",
            "lecture",
            "lectures",
            "lecturing",
            "pedagogy",
            "pedagogical",
            "course",
            "courses",
            "undergraduate",
            "graduate",
            "tutorial",
            "tutorials",
            "classroom",
            "instruction",
            "seminar",
            "seminars",
            "laboratory session",
            "laboratory sessions",
            "lab session",
            "course delivery",
            "instructional delivery",
            "lecture delivery",
        ),
        jd_cues=(
            "teach",
            "teaching",
            "lecture",
            "lectures",
            "lecturer",
            "tutorial",
            "tutorials",
            "course",
            "courses",
            "undergraduate",
            "pedagogy",
            "classroom",
            "laboratory session",
            "laboratory sessions",
        ),
        evidence_sources=("cv", "interview"),
    ),
    "research_publications": CompetencyCluster(
        competency_id="research_publications",
        onet_code="25-1021.00",
        esco_label="Conduct scholarly research and publish",
        match_phrases=(
            "research",
            "publication",
            "publications",
            "publish",
            "published",
            "paper",
            "papers",
            "journal",
            "journals",
            "conference",
            "conferences",
            "ieee",
            "acm",
            "neurips",
            "icml",
            "iclr",
            "acl",
            "emnlp",
            "peer-reviewed",
            "scholarly",
            "dissertation",
            "post-doctoral",
            "postdoctoral",
            "post-doc",
        ),
        jd_cues=(
            "research",
            "publication",
            "publications",
            "publish",
            "journal",
            "journals",
            "conference",
            "conferences",
            "ieee",
            "acm",
            "neurips",
            "icml",
            "iclr",
            "acl",
            "emnlp",
            "scholarly",
            "peer-reviewed",
        ),
        evidence_sources=("cv", "publications"),
    ),
    "academic_qualifications": CompetencyCluster(
        competency_id="academic_qualifications",
        onet_code="25-1021.00",
        esco_label="Postsecondary academic credentials",
        match_phrases=(
            "phd",
            "ph.d",
            "doctorate",
            "doctoral",
            "master",
            "master's",
            "masters",
            "m.sc",
            "msc",
            "bachelor",
            "bachelor's",
            "bachelors",
            "b.sc",
            "bsc",
            "b.tech",
            "m.tech",
            "degree",
            "academic qualification",
        ),
        jd_cues=(
            "phd",
            "ph.d",
            "doctorate",
            "doctoral",
            "master",
            "master's",
            "m.sc",
            "bachelor",
            "bachelor's",
            "degree",
        ),
        evidence_sources=("cv", "certifications"),
    ),
    "grant_funding": CompetencyCluster(
        competency_id="grant_funding",
        onet_code="25-1021.00",
        esco_label="Secure research grants and funding",
        match_phrases=(
            "grant",
            "grants",
            "funding",
            "external funding",
            "research funding",
            "proposal",
            "proposals",
            "fellowship",
        ),
        jd_cues=(
            "grant",
            "grants",
            "funding",
            "external funding",
            "research funding",
            "proposal",
            "fellowship",
        ),
        evidence_sources=("cv", "publications"),
    ),
    "student_mentoring": CompetencyCluster(
        competency_id="student_mentoring",
        onet_code="25-1021.00",
        esco_label="Mentor and supervise students",
        match_phrases=(
            "mentor",
            "mentoring",
            "mentorship",
            "supervise",
            "supervising",
            "supervision",
            "graduate student",
            "graduate students",
            "phd student",
            "trainee",
            "trainees",
            "junior researcher",
            "junior researchers",
        ),
        jd_cues=(
            "mentor",
            "mentoring",
            "supervise",
            "supervising",
            "supervision",
            "graduate student",
            "graduate students",
            "junior researchers",
        ),
        evidence_sources=("cv", "interview"),
    ),
    "student_advising": CompetencyCluster(
        competency_id="student_advising",
        onet_code="25-1021.00",
        esco_label="Advise students academically",
        match_phrases=(
            "advise",
            "advising",
            "advisement",
            "pastoral",
            "tutor",
            "undergraduate student",
            "undergraduate students",
            "student support",
        ),
        jd_cues=(
            "advise",
            "advising",
            "pastoral",
            "student support",
        ),
        evidence_sources=("cv", "interview"),
    ),
    "curriculum_development": CompetencyCluster(
        competency_id="curriculum_development",
        onet_code="25-1021.00",
        esco_label="Develop curricula and assessments",
        match_phrases=(
            "curriculum",
            "curricula",
            "syllabus",
            "course design",
            "course module",
            "course modules",
            "curriculum module",
            "curriculum modules",
            "assessment",
            "assessments",
            "marking",
            "grading",
            "program development",
        ),
        jd_cues=(
            "curriculum",
            "syllabus",
            "course design",
            "assessment",
            "assessments",
            "marking",
            "programme development",
            "program development",
        ),
        evidence_sources=("cv", "interview"),
    ),
    "technical_domain_expertise": CompetencyCluster(
        competency_id="technical_domain_expertise",
        onet_code="25-1021.00",
        esco_label="Computer science and mathematical foundations",
        match_phrases=(
            "computer science",
            "computing",
            "algorithm",
            "algorithms",
            "data structure",
            "data structures",
            "operating system",
            "operating systems",
            "computational",
            "mathematics",
            "mathematical",
            "optimisation",
            "optimization",
            "quantum mechanics",
            "statistical mechanics",
            "biology",
            "bioinformatics",
            "machine learning",
        ),
        jd_cues=(
            "algorithms",
            "data structures",
            "operating systems",
            "computational",
            "mathematics",
            "optimisation",
            "optimization",
            "quantum",
            "biology",
            "computing",
        ),
        evidence_sources=("cv", "publications"),
    ),
    "departmental_service": CompetencyCluster(
        competency_id="departmental_service",
        onet_code="25-1021.00",
        esco_label="Academic governance and departmental service",
        match_phrases=(
            "departmental service",
            "committee",
            "committees",
            "administration",
            "administrative",
            "governance",
            "faculty service",
            "citizenship",
        ),
        jd_cues=(
            "departmental service",
            "committee",
            "committees",
            "administrative",
        ),
        evidence_sources=("cv",),
    ),
    "ml_frameworks": CompetencyCluster(
        competency_id="ml_frameworks",
        onet_code="15-2051.00",
        esco_label="Machine learning frameworks and AI systems",
        match_phrases=(
            "pytorch",
            "tensorflow",
            "scikit-learn",
            "sklearn",
            "jax",
            "keras",
            "huggingface",
            "hugging face",
            "transformers",
            "transformer",
            "llm",
            "llms",
            "large language model",
            "large language models",
            "xgboost",
            "deep learning",
            "machine learning",
            "ml",
            "ai",
            "nlp",
            "natural language processing",
            "computer vision",
            "multimodal",
            "generative ai",
            "langgraph",
            "langchain",
            "reinforcement learning",
            "foundation model",
            "foundation models",
            "robot learning",
            "imitation learning",
            "3d perception",
        ),
        jd_cues=(
            "pytorch",
            "tensorflow",
            "scikit-learn",
            "sklearn",
            "jax",
            "keras",
            "huggingface",
            "transformers",
            "llm",
            "llms",
            "large language model",
            "large language models",
            "deep learning",
            "machine learning",
            "nlp",
            "computer vision",
            "generative ai",
            "multimodal",
            "foundation model",
            "reinforcement learning",
        ),
        evidence_sources=("cv", "code_repos"),
    ),
    "model_training_evaluation": CompetencyCluster(
        competency_id="model_training_evaluation",
        onet_code="15-2051.00",
        esco_label="Model training, experimentation, and statistical evaluation",
        match_phrases=(
            "train",
            "training",
            "fine-tuning",
            "fine-tune",
            "finetuning",
            "eval",
            "evaluation",
            "evaluations",
            "evaluate",
            "evaluating",
            "benchmark",
            "benchmarks",
            "metric",
            "metrics",
            "experiment",
            "experiments",
            "ablation",
            "quantization",
            "hyperparameter",
            "statistical",
            "statistics",
            "a/b testing",
            "a/b",
            "hypothesis",
            "modeling",
            "modelling",
            "predictive",
        ),
        jd_cues=(
            "training",
            "fine-tuning",
            "fine-tune",
            "evaluation",
            "evaluations",
            "benchmark",
            "benchmarks",
            "ablation",
            "statistical",
            "a/b",
            "hypothesis",
            "experiment",
            "predictive model",
        ),
        evidence_sources=("cv", "code_repos"),
    ),
    "data_pipelines": CompetencyCluster(
        competency_id="data_pipelines",
        onet_code="15-2051.00",
        esco_label="Data engineering and analytical pipelines",
        match_phrases=(
            "data pipeline",
            "data pipelines",
            "feature engineering",
            "etl",
            "elt",
            "pandas",
            "numpy",
            "spark",
            "apache spark",
            "kafka",
            "airflow",
            "dbt",
            "dataset",
            "datasets",
            "data processing",
            "data visualization",
            "matplotlib",
            "tableau",
            "power bi",
        ),
        jd_cues=(
            "data pipeline",
            "data pipelines",
            "feature engineering",
            "etl",
            "pandas",
            "numpy",
            "spark",
            "kafka",
            "airflow",
            "dbt",
            "matplotlib",
        ),
        evidence_sources=("cv", "code_repos"),
    ),
    "core_software_principles": CompetencyCluster(
        competency_id="core_software_principles",
        onet_code="15-1252.00",
        esco_label="Software engineering principles and production code",
        match_phrases=(
            "software engineering",
            "software development",
            "python",
            "c++",
            "golang",
            "go",
            "git",
            "version control",
            "clean code",
            "production code",
            "engineering discipline",
            "distributed training",
            "cuda",
            "object-oriented",
            "design document",
            "design documents",
            "scripting",
            "programming",
        ),
        jd_cues=(
            "software engineering",
            "clean code",
            "production code",
            "git",
            "version control",
            "c++",
            "cuda",
            "distributed training",
            "programming",
        ),
        evidence_sources=("cv", "code_repos"),
    ),
    "mlops_serving": CompetencyCluster(
        competency_id="mlops_serving",
        onet_code="15-2051.00",
        esco_label="MLOps, model deployment, and inference serving",
        match_phrases=(
            "mlops",
            "mlflow",
            "weights & biases",
            "wandb",
            "fastapi",
            "flask",
            "serving",
            "inference",
            "deploy",
            "deployment",
            "productionize",
            "productionizing",
            "model versioning",
            "vllm",
            "tensorrt",
            "onnx",
            "docker",
            "kubernetes",
            "k8s",
            "ray",
        ),
        jd_cues=(
            "mlops",
            "mlflow",
            "weights & biases",
            "wandb",
            "fastapi",
            "inference",
            "serving",
            "productionize",
            "model deployment",
            "model versioning",
            "vllm",
            "tensorrt",
        ),
        evidence_sources=("cv", "code_repos"),
    ),
    "cloud_infrastructure": CompetencyCluster(
        competency_id="cloud_infrastructure",
        onet_code="15-1244.00",
        esco_label="Cloud platform infrastructure management",
        match_phrases=(
            "aws",
            "gcp",
            "google cloud",
            "azure",
            "cloud",
            "multi-cloud",
            "ec2",
            "s3",
            "vpc",
            "eks",
            "gke",
            "aks",
            "compute",
            "cloud infrastructure",
            "cloud storage",
            "dgx cloud",
        ),
        jd_cues=(
            "aws",
            "gcp",
            "google cloud",
            "azure",
            "multi-cloud",
            "cloud infrastructure",
            "ec2",
            "eks",
            "gke",
            "vpc",
        ),
        evidence_sources=("cv", "code_repos"),
    ),
    "containers_orchestration": CompetencyCluster(
        competency_id="containers_orchestration",
        onet_code="15-1244.00",
        esco_label="Containerization and orchestration",
        match_phrases=(
            "kubernetes",
            "k8s",
            "docker",
            "container",
            "containers",
            "containerized",
            "containerised",
            "helm",
            "ecs",
            "pod",
            "pods",
            "orchestration",
            "operators",
            "microservice",
            "microservices",
        ),
        jd_cues=(
            "kubernetes",
            "k8s",
            "docker",
            "container",
            "containers",
            "containerised",
            "containerized",
            "helm",
            "ecs",
            "orchestration",
        ),
        evidence_sources=("cv", "code_repos"),
    ),
    "ci_cd_automation": CompetencyCluster(
        competency_id="ci_cd_automation",
        onet_code="15-1244.00",
        esco_label="Continuous integration and continuous delivery",
        match_phrases=(
            "ci/cd",
            "cicd",
            "ci",
            "cd",
            "github actions",
            "gitlab",
            "gitlab ci",
            "jenkins",
            "argocd",
            "argo cd",
            "pipeline",
            "pipelines",
            "build automation",
            "release pipeline",
            "release pipelines",
            "release engineering",
            "release management",
            "automation",
            "source control",
        ),
        jd_cues=(
            "ci/cd",
            "cicd",
            "github actions",
            "gitlab",
            "jenkins",
            "argocd",
            "continuous integration",
            "continuous delivery",
            "automation",
        ),
        evidence_sources=("cv", "code_repos"),
    ),
    "infrastructure_as_code": CompetencyCluster(
        competency_id="infrastructure_as_code",
        onet_code="15-1244.00",
        esco_label="Infrastructure as Code and configuration automation",
        match_phrases=(
            "terraform",
            "pulumi",
            "ansible",
            "cloudformation",
            "iac",
            "infrastructure as code",
            "gitops",
            "configuration management",
            "provisioning",
            "puppet",
            "chef",
        ),
        jd_cues=(
            "terraform",
            "pulumi",
            "ansible",
            "cloudformation",
            "iac",
            "infrastructure as code",
            "gitops",
            "configuration management",
        ),
        evidence_sources=("cv", "code_repos"),
    ),
    "monitoring_observability": CompetencyCluster(
        competency_id="monitoring_observability",
        onet_code="15-1244.00",
        esco_label="Monitoring, observability, and incident reliability",
        match_phrases=(
            "prometheus",
            "grafana",
            "datadog",
            "observability",
            "monitoring",
            "logging",
            "telemetry",
            "slo",
            "slos",
            "sla",
            "slas",
            "alerting",
            "incident",
            "incidents",
            "on-call",
            "postmortem",
            "post-incident",
            "reliability",
            "availability",
            "remediation",
            "splunk",
            "opentelemetry",
        ),
        jd_cues=(
            "prometheus",
            "grafana",
            "datadog",
            "observability",
            "monitoring",
            "telemetry",
            "slo",
            "sla",
            "incident",
            "on-call",
            "postmortem",
            "reliability",
            "availability",
        ),
        evidence_sources=("cv", "code_repos"),
    ),
    "security_networking": CompetencyCluster(
        competency_id="security_networking",
        onet_code="15-1244.00",
        esco_label="Systems security, IAM, and networking",
        match_phrases=(
            "security",
            "iam",
            "tls",
            "ssl",
            "vpn",
            "firewall",
            "networking",
            "network",
            "dns",
            "tcp",
            "tcp/ip",
            "zero trust",
            "compliance",
            "soc2",
            "soc 2",
            "hipaa",
            "clearance",
            "ts/sci",
            "secrets management",
            "identity management",
            "sso",
            "oauth",
            "oidc",
            "authentication",
            "authorization",
        ),
        jd_cues=(
            "security",
            "iam",
            "tls",
            "ssl",
            "vpn",
            "firewall",
            "networking",
            "dns",
            "tcp",
            "clearance",
            "ts/sci",
            "compliance",
            "identity management",
            "sso",
            "oauth",
            "authentication",
        ),
        evidence_sources=("cv", "certifications"),
    ),
    "scripting_automation": CompetencyCluster(
        competency_id="scripting_automation",
        onet_code="15-1244.00",
        esco_label="Linux administration and automation scripting",
        match_phrases=(
            "linux",
            "unix",
            "ubuntu",
            "rhel",
            "bash",
            "shell",
            "scripting",
            "python",
            "go",
            "golang",
            "systems administration",
            "tooling",
        ),
        jd_cues=(
            "linux",
            "unix",
            "ubuntu",
            "bash",
            "shell",
            "scripting",
            "systems administration",
        ),
        evidence_sources=("cv", "code_repos"),
    ),
    "programming_languages": CompetencyCluster(
        competency_id="programming_languages",
        onet_code="15-1252.00",
        esco_label="Software programming languages",
        match_phrases=(
            "python",
            "java",
            "typescript",
            "javascript",
            "go",
            "golang",
            "rust",
            "c++",
            "c#",
            "ruby",
            "kotlin",
            "scala",
            "node.js",
            "nodejs",
            "programming",
            "coding",
            "backend language",
        ),
        jd_cues=(
            "python",
            "java",
            "typescript",
            "javascript",
            "go",
            "golang",
            "rust",
            "c++",
            "c#",
            "ruby",
            "kotlin",
            "node.js",
            "programming",
        ),
        evidence_sources=("cv", "code_repos"),
    ),
    "api_architecture": CompetencyCluster(
        competency_id="api_architecture",
        onet_code="15-1252.00",
        esco_label="API and backend service architecture",
        match_phrases=(
            "api",
            "apis",
            "rest",
            "restful",
            "graphql",
            "grpc",
            "backend",
            "microservice",
            "microservices",
            "http",
            "endpoint",
            "endpoints",
            "web service",
            "web services",
            "backend service",
            "backend services",
            "rest service",
            "rest services",
            "api service",
            "api services",
            "oauth",
            "third-party api",
            "third-party apis",
            "third-party integration",
            "third-party integrations",
        ),
        jd_cues=(
            "api",
            "apis",
            "rest",
            "graphql",
            "grpc",
            "backend",
            "microservice",
            "microservices",
            "endpoint",
        ),
        evidence_sources=("cv", "code_repos"),
    ),
    "databases_storage": CompetencyCluster(
        competency_id="databases_storage",
        onet_code="15-1252.00",
        esco_label="Database systems and data storage",
        match_phrases=(
            "sql",
            "postgresql",
            "postgres",
            "mysql",
            "mongodb",
            "redis",
            "dynamodb",
            "bigquery",
            "snowflake",
            "database",
            "databases",
            "schema",
            "query",
            "storage",
            "data model",
            "data models",
            "nosql",
            "warehouse",
            "vector database",
            "vector databases",
            "vector search",
            "vector store",
            "pgvector",
            "pinecone",
        ),
        jd_cues=(
            "sql",
            "postgresql",
            "postgres",
            "mysql",
            "mongodb",
            "redis",
            "dynamodb",
            "bigquery",
            "snowflake",
            "database",
            "databases",
            "storage",
            "data model",
        ),
        evidence_sources=("cv", "code_repos"),
    ),
    "cloud_deployment": CompetencyCluster(
        competency_id="cloud_deployment",
        onet_code="15-1252.00",
        esco_label="Cloud deployment and DevOps practices",
        match_phrases=(
            "docker",
            "kubernetes",
            "k8s",
            "aws",
            "gcp",
            "azure",
            "cloud",
            "deploy",
            "deployment",
            "ci/cd",
            "cicd",
            "git",
        ),
        jd_cues=(
            "docker",
            "kubernetes",
            "aws",
            "gcp",
            "azure",
            "cloud",
            "deploy",
            "ci/cd",
        ),
        evidence_sources=("cv", "code_repos"),
    ),
    "testing_code_quality": CompetencyCluster(
        competency_id="testing_code_quality",
        onet_code="15-1252.00",
        esco_label="Software testing, QA, and code review",
        match_phrases=(
            "testing",
            "unit test",
            "unit tests",
            "unit testing",
            "integration test",
            "integration tests",
            "integration testing",
            "automated test",
            "automated tests",
            "pytest",
            "qa",
            "code review",
            "code reviews",
            "quality",
            "tdd",
            "debugging",
            "highly tested",
        ),
        jd_cues=(
            "testing",
            "unit test",
            "unit tests",
            "integration test",
            "integration tests",
            "automated tests",
            "pytest",
            "code review",
            "code reviews",
            "tdd",
            "qa",
        ),
        evidence_sources=("cv", "code_repos"),
    ),
    "system_design": CompetencyCluster(
        competency_id="system_design",
        onet_code="15-1252.00",
        esco_label="Distributed systems and software architecture",
        match_phrases=(
            "architecture",
            "system design",
            "systems design",
            "scalable",
            "scalability",
            "distributed",
            "distributed systems",
            "performance",
            "latency",
            "concurrency",
            "concurrent",
            "fault tolerance",
            "high availability",
            "benchmarking",
            "reliability",
        ),
        jd_cues=(
            "architecture",
            "system design",
            "scalable",
            "scalability",
            "distributed",
            "concurrency",
            "concurrent",
            "latency",
            "high availability",
            "fault tolerance",
        ),
        evidence_sources=("cv", "code_repos"),
    ),
    "frontend_ui": CompetencyCluster(
        competency_id="frontend_ui",
        onet_code="15-1252.00",
        esco_label="Frontend engineering and user interfaces",
        match_phrases=(
            "react",
            "vue",
            "angular",
            "frontend",
            "front-end",
            "html",
            "css",
            "ui",
            "ux",
            "dom",
            "next.js",
            "nextjs",
            "web interface",
        ),
        jd_cues=(
            "react",
            "vue",
            "angular",
            "frontend",
            "front-end",
            "html",
            "css",
            "next.js",
            "ui",
            "ux",
        ),
        evidence_sources=("cv", "code_repos", "links"),
    ),
    "communication_stakeholder": CompetencyCluster(
        competency_id="communication_stakeholder",
        onet_code="15-2051.00",
        esco_label="Stakeholder communication and collaboration",
        match_phrases=(
            "stakeholder",
            "stakeholders",
            "communicate",
            "communication",
            "present",
            "presenting",
            "cross-functional",
            "collaborate",
            "collaboration",
            "non-technical",
            "interpersonal",
        ),
        jd_cues=(
            "stakeholder",
            "stakeholders",
            "non-technical",
            "presenting",
            "cross-functional",
            "communicate",
            "communication",
        ),
        evidence_sources=("cv", "interview"),
    ),
    "experience_tenure": CompetencyCluster(
        competency_id="experience_tenure",
        onet_code="15-1252.00",
        esco_label="Relevant professional tenure and delivery track record",
        match_phrases=(
            "relevant experience",
            "work experience",
            "years",
            "tenure",
            "track record",
            "delivery history",
            "seniority",
        ),
        jd_cues=(
            "years of experience",
            "years experience",
            "relevant experience",
            "track record",
        ),
        evidence_sources=("cv",),
    ),
    "clinical_patient_care": CompetencyCluster(
        competency_id="clinical_patient_care",
        onet_code="29-1141.00",
        esco_label="Clinical patient assessment, triage, and bedside care",
        match_phrases=(
            "patient care",
            "clinical",
            "triage",
            "vital signs",
            "icu",
            "acute care",
            "bedside",
            "care plan",
            "nursing assessment",
            "emergency",
        ),
        jd_cues=(
            "patient care",
            "triage",
            "icu",
            "acute care",
            "vital signs",
            "clinical",
            "bedside",
        ),
        evidence_sources=("cv",),
    ),
    "nursing_licensure_compliance": CompetencyCluster(
        competency_id="nursing_licensure_compliance",
        onet_code="29-1141.00",
        esco_label="Nursing licensure, BLS/ACLS, and healthcare compliance",
        match_phrases=(
            "rn license",
            "registered nurse",
            "bls",
            "acls",
            "hipaa",
            "licensure",
            "nursing certification",
            "state board",
            "certification",
            "license",
        ),
        jd_cues=(
            "rn license",
            "bls",
            "acls",
            "hipaa",
            "licensure",
            "registered nurse",
        ),
        evidence_sources=("cv", "certifications"),
    ),
    "electronic_health_records": CompetencyCluster(
        competency_id="electronic_health_records",
        onet_code="29-1141.00",
        esco_label="Electronic Health Records (EHR) and clinical charting",
        match_phrases=(
            "ehr",
            "epic",
            "cerner",
            "electronic health record",
            "charting",
            "clinical documentation",
            "emr",
        ),
        jd_cues=("ehr", "epic", "cerner", "charting", "clinical documentation", "emr"),
        evidence_sources=("cv",),
    ),
    "medication_administration": CompetencyCluster(
        competency_id="medication_administration",
        onet_code="29-1141.00",
        esco_label="Medication administration and patient safety protocols",
        match_phrases=(
            "medication",
            "iv therapy",
            "infusion",
            "pharmacology",
            "dosage",
            "sterile",
            "infection control",
        ),
        jd_cues=("medication", "iv therapy", "infusion", "dosage", "infection control"),
        evidence_sources=("cv",),
    ),
    "supply_chain_inventory": CompetencyCluster(
        competency_id="supply_chain_inventory",
        onet_code="13-1081.00",
        esco_label="Supply chain coordination and inventory control",
        match_phrases=(
            "inventory",
            "supply chain",
            "warehouse",
            "procurement",
            "stock",
            "cycle count",
            "purchase order",
            "fulfillment",
            "vendor",
        ),
        jd_cues=("inventory", "supply chain", "warehouse", "procurement", "fulfillment"),
        evidence_sources=("cv",),
    ),
    "freight_scheduling_routing": CompetencyCluster(
        competency_id="freight_scheduling_routing",
        onet_code="13-1081.00",
        esco_label="Freight dispatch, carrier routing, and customs scheduling",
        match_phrases=(
            "freight",
            "dispatch",
            "routing",
            "shipment",
            "carrier",
            "bill of lading",
            "customs",
            "fleet",
            "delivery schedule",
        ),
        jd_cues=("freight", "dispatch", "routing", "shipment", "carrier", "customs"),
        evidence_sources=("cv",),
    ),
    "warehouse_erp_systems": CompetencyCluster(
        competency_id="warehouse_erp_systems",
        onet_code="13-1081.00",
        esco_label="Warehouse management (WMS) and ERP software operations",
        match_phrases=(
            "wms",
            "sap",
            "erp",
            "manifest",
            "barcode",
            "rfid",
            "logistics software",
            "spreadsheet",
            "excel",
        ),
        jd_cues=("wms", "sap", "erp", "manifest", "excel"),
        evidence_sources=("cv",),
    ),
    "safety_regulatory_compliance": CompetencyCluster(
        competency_id="safety_regulatory_compliance",
        onet_code="13-1081.00",
        esco_label="OSHA workplace safety, hazmat, and regulatory compliance",
        match_phrases=(
            "osha",
            "dot",
            "hazmat",
            "safety",
            "forklift",
            "compliance",
            "inspection",
            "audit",
        ),
        jd_cues=("osha", "dot", "hazmat", "safety", "inspection"),
        evidence_sources=("cv", "certifications"),
    ),
    "front_desk_visitor_management": CompetencyCluster(
        competency_id="front_desk_visitor_management",
        onet_code="43-4171.00",
        esco_label="Front desk reception, visitor check-in, and call handling",
        match_phrases=(
            "front desk",
            "visitor",
            "reception",
            "check-in",
            "phone",
            "switchboard",
            "greeting",
            "mail",
            "courier",
        ),
        jd_cues=("front desk", "visitor", "reception", "switchboard", "greeting", "mail"),
        evidence_sources=("cv", "interview"),
    ),
    "appointment_calendar_scheduling": CompetencyCluster(
        competency_id="appointment_calendar_scheduling",
        onet_code="43-4171.00",
        esco_label="Calendar coordination, booking, and meeting room scheduling",
        match_phrases=(
            "appointment",
            "calendar",
            "scheduling",
            "booking",
            "conference room",
            "reservation",
            "travel",
        ),
        jd_cues=("appointment", "calendar", "scheduling", "booking", "conference room"),
        evidence_sources=("cv",),
    ),
    "office_admin_tools": CompetencyCluster(
        competency_id="office_admin_tools",
        onet_code="43-4171.00",
        esco_label="Office administration, clerical records, and productivity suites",
        match_phrases=(
            "office",
            "clerical",
            "data entry",
            "filing",
            "microsoft office",
            "google workspace",
            "invoice",
            "excel",
            "word",
        ),
        jd_cues=("clerical", "data entry", "microsoft office", "google workspace", "filing"),
        evidence_sources=("cv",),
    ),
}

_ROLE_STANDARDS_LIST: tuple[RoleStandard, ...] = (
    RoleStandard(
        role_name="Assistant Professor (Computer Science)",
        onet_code="25-1021.00",
        onet_title="Computer Science Teachers, Postsecondary",
        esco_code="2310",
        esco_label="University and higher education teachers",
        core_competencies=(
            "teaching_pedagogy",
            "research_publications",
            "academic_qualifications",
            "grant_funding",
            "student_mentoring",
            "technical_domain_expertise",
            "departmental_service",
        ),
        default_evidence_sources=("cv", "publications"),
    ),
    RoleStandard(
        role_name="Lecturer (Computer Science)",
        onet_code="25-1021.00",
        onet_title="Computer Science Teachers, Postsecondary",
        esco_code="2310",
        esco_label="University and higher education teachers",
        core_competencies=(
            "teaching_pedagogy",
            "curriculum_development",
            "student_advising",
            "student_mentoring",
            "academic_qualifications",
            "research_publications",
            "technical_domain_expertise",
            "departmental_service",
        ),
        default_evidence_sources=("cv", "interview"),
    ),
    RoleStandard(
        role_name="DevOps Engineer",
        onet_code="15-1244.00",
        onet_title="Network and Computer Systems Administrators",
        esco_code="2522",
        esco_label="Systems administrators",
        core_competencies=(
            "cloud_infrastructure",
            "containers_orchestration",
            "ci_cd_automation",
            "infrastructure_as_code",
            "monitoring_observability",
            "security_networking",
            "scripting_automation",
            "experience_tenure",
            "academic_qualifications",
        ),
        default_evidence_sources=("cv", "code_repos"),
    ),
    RoleStandard(
        role_name="Software Engineer",
        onet_code="15-1252.00",
        onet_title="Software Developers",
        esco_code="2512",
        esco_label="Software developers",
        core_competencies=(
            "programming_languages",
            "api_architecture",
            "databases_storage",
            "testing_code_quality",
            "cloud_deployment",
            "system_design",
            "frontend_ui",
            "security_networking",
            "experience_tenure",
            "academic_qualifications",
        ),
        default_evidence_sources=("cv", "code_repos"),
    ),
    RoleStandard(
        role_name="Machine Learning Engineer",
        onet_code="15-2051.00",
        onet_title="Data Scientists",
        esco_code="2511",
        esco_label="Systems analysts and machine learning engineers",
        core_competencies=(
            "ml_frameworks",
            "model_training_evaluation",
            "mlops_serving",
            "data_pipelines",
            "core_software_principles",
            "databases_storage",
            "research_publications",
            "communication_stakeholder",
            "experience_tenure",
            "academic_qualifications",
        ),
        default_evidence_sources=("cv", "code_repos"),
    ),
    RoleStandard(
        role_name="Registered Nurse (Healthcare)",
        onet_code="29-1141.00",
        onet_title="Registered Nurses",
        esco_code="2221",
        esco_label="Nursing professionals",
        core_competencies=(
            "clinical_patient_care",
            "nursing_licensure_compliance",
            "electronic_health_records",
            "medication_administration",
            "communication_stakeholder",
            "experience_tenure",
        ),
        default_evidence_sources=("cv", "certifications"),
    ),
    RoleStandard(
        role_name="Logistics Coordinator",
        onet_code="13-1081.00",
        onet_title="Logisticians",
        esco_code="3331",
        esco_label="Clearing and forwarding agents and logistics coordinators",
        core_competencies=(
            "supply_chain_inventory",
            "freight_scheduling_routing",
            "warehouse_erp_systems",
            "safety_regulatory_compliance",
            "communication_stakeholder",
            "experience_tenure",
        ),
        default_evidence_sources=("cv",),
    ),
    RoleStandard(
        role_name="Front Desk Receptionist",
        onet_code="43-4171.00",
        onet_title="Receptionists and Information Clerks",
        esco_code="4226",
        esco_label="Receptionists (general)",
        core_competencies=(
            "front_desk_visitor_management",
            "appointment_calendar_scheduling",
            "office_admin_tools",
            "communication_stakeholder",
            "experience_tenure",
        ),
        default_evidence_sources=("cv", "interview"),
    ),
    RoleStandard(
        role_name="Sparse Posting",
        onet_code="00-0000.00",
        onet_title="General Unspecified Posting",
        esco_code="0000",
        esco_label="Unspecified role",
        core_competencies=(
            "communication_stakeholder",
            "experience_tenure",
        ),
        default_evidence_sources=("cv",),
    ),
)

ROLE_STANDARDS: dict[str, RoleStandard] = {s.role_name: s for s in _ROLE_STANDARDS_LIST}

_ROLE_ALIASES: dict[str, str] = {
    "assistant_professor": "Assistant Professor (Computer Science)",
    "assistant professor": "Assistant Professor (Computer Science)",
    "lecturer": "Lecturer (Computer Science)",
    "devops_engineer": "DevOps Engineer",
    "devops": "DevOps Engineer",
    "sre": "DevOps Engineer",
    "site reliability engineer": "DevOps Engineer",
    "cloud platform engineer": "DevOps Engineer",
    "software_engineer": "Software Engineer",
    "software engineer": "Software Engineer",
    "backend": "Software Engineer",
    "fullstack": "Software Engineer",
    "machine_learning_engineer": "Machine Learning Engineer",
    "machine learning engineer": "Machine Learning Engineer",
    "research_scientist": "Machine Learning Engineer",
    "data_scientist": "Machine Learning Engineer",
    "healthcare": "Registered Nurse (Healthcare)",
    "registered_nurse": "Registered Nurse (Healthcare)",
    "registered nurse": "Registered Nurse (Healthcare)",
    "nurse": "Registered Nurse (Healthcare)",
    "logistics": "Logistics Coordinator",
    "logistics_coordinator": "Logistics Coordinator",
    "logistics coordinator": "Logistics Coordinator",
    "reception": "Front Desk Receptionist",
    "receptionist": "Front Desk Receptionist",
    "front desk receptionist": "Front Desk Receptionist",
    "sparse": "Sparse Posting",
    "sparse posting": "Sparse Posting",
}

_PHRASE_REGEX_CACHE: dict[str, re.Pattern[str]] = {}


def _phrase_pattern(phrase: str) -> re.Pattern[str]:
    cached = _PHRASE_REGEX_CACHE.get(phrase)
    if cached is not None:
        return cached
    norm = phrase.lower()
    escaped = re.escape(norm)
    if norm == "go":
        pattern = re.compile(rf"(?<![a-z0-9-]){escaped}(?![a-z0-9-])", re.IGNORECASE)
    elif norm.endswith(("+", "#")):
        pattern = re.compile(rf"(?<![a-z0-9]){escaped}(?![a-z])", re.IGNORECASE)
    else:
        pattern = re.compile(rf"(?<![a-z0-9]){escaped}(?![a-z0-9])", re.IGNORECASE)
    _PHRASE_REGEX_CACHE[phrase] = pattern
    return pattern


def phrase_in_text(phrase: str, text: str) -> bool:
    """Case-insensitive, token-boundary-safe phrase lookup."""
    if not phrase or not text:
        return False
    return bool(_phrase_pattern(phrase).search(text))


def resolve_role_standard(role_or_slug: str) -> RoleStandard:
    """Resolve scraped role name or benchmark slug to its O*NET/ESCO RoleStandard."""
    if role_or_slug in ROLE_STANDARDS:
        return ROLE_STANDARDS[role_or_slug]
    norm = role_or_slug.strip().lower()
    if norm in _ROLE_ALIASES:
        return ROLE_STANDARDS[_ROLE_ALIASES[norm]]
    for name, std in ROLE_STANDARDS.items():
        if norm in name.lower():
            return std
    return ROLE_STANDARDS["Software Engineer"]


def is_soft_skill_dimension(dim: Dimension) -> bool:
    """Return True if a Dimension represents a generic interpersonal soft skill."""
    combined = f"{dim.key} {dim.name}"
    tokens = re.findall(r"[a-z0-9]+", combined.lower())
    if not tokens:
        return False
    token_set = set(tokens)
    norm = "_".join(tokens)
    matched = [
        term for term in _SOFT_SKILL_TERMS if re.search(rf"(?:^|_){re.escape(term)}s?(?:_|$)", norm)
    ]
    if not matched:
        return False
    if matched == ["communication"] and (
        any(phrase_in_text(term, combined) for term in _LANGUAGE_EXEMPT_TERMS)
        or (token_set & _TECH_COMM_CONTEXT)
        or _TECH_SERVICE_COMM_RE.search(norm)
    ):
        return False
    return True


def dimension_haystack(dim: Dimension) -> str:
    """Return normalized text across key, name, and description for semantic matching."""
    return f"{dim.key.replace('_', ' ')} {dim.name} {dim.description}".lower()


def dimension_matches_competency(dim: Dimension, competency_id: str) -> bool:
    """Check if a generated Dimension semantically matches an O*NET/GT competency."""
    haystack = dimension_haystack(dim)
    cluster = COMPETENCY_CLUSTERS.get(competency_id)
    if cluster is not None:
        if competency_id == "communication_stakeholder" and not is_soft_skill_dimension(dim):
            # Allow visualization/presentation dimensions, avoid matching technical comms
            non_comm_phrases = [p for p in cluster.match_phrases if p != "communication"]
            return any(phrase_in_text(p, haystack) for p in non_comm_phrases)
        if cluster.match_phrases:
            return any(phrase_in_text(phrase, haystack) for phrase in cluster.match_phrases)

    exp_tokens = {t for t in competency_id.lower().replace("-", "_").split("_") if len(t) >= 3}
    gen_tokens = set(re.findall(r"[a-z0-9]+", haystack))
    return bool(exp_tokens & gen_tokens)


def find_matched_competencies(draft: RubricDraft, target_keys: Sequence[str]) -> set[str]:
    """Return the subset of `target_keys` matched by at least one dimension in `draft`."""
    matched: set[str] = set()
    for key in target_keys:
        if any(dimension_matches_competency(dim, key) for dim in draft.dimensions):
            matched.add(key)
    return matched


def _substantive_tokens(text: str) -> set[str]:
    tokens = re.findall(r"[a-z0-9+#]+", text.lower())
    return {t for t in tokens if len(t) >= 3 and t not in _STOPWORDS and not t.isdigit()}


def is_dimension_grounded(
    dim: Dimension,
    allowed_keys: Sequence[str],
    jd_text: str = "",
) -> bool:
    """Return True if `dim` aligns with O*NET/GT clusters or substantive JD requirements."""
    label_text = _normalize_quotes(f"{dim.key.replace('_', ' ')} {dim.name}")
    desc_text = _normalize_quotes(dim.description)
    if _BOILERPLATE_DIM_RE.search(label_text) or _BOILERPLATE_DIM_RE.search(desc_text):
        return False

    if any(dimension_matches_competency(dim, key) for key in allowed_keys):
        return True

    # Also treat explicit academic qualification / tenure dimensions as grounded when
    # the JD text mentions degrees or years of experience.
    if jd_text:
        if dimension_matches_competency(dim, "academic_qualifications") and any(
            phrase_in_text(p, jd_text)
            for p in COMPETENCY_CLUSTERS["academic_qualifications"].jd_cues
        ):
            return True
        if dimension_matches_competency(dim, "experience_tenure") and (
            re.search(r"\b\d+\s*\+?\s*(?:years?|yrs?)\b", jd_text, re.IGNORECASE)
            or phrase_in_text("relevant experience", jd_text)
            or phrase_in_text("work experience", jd_text)
        ):
            return True

        dim_tokens = _substantive_tokens(f"{label_text} {desc_text}")
        jd_tokens = _substantive_tokens(_normalize_quotes(jd_text))
        overlap = dim_tokens & jd_tokens
        if len(overlap) >= 2:
            return True
    return False


def detect_jd_competencies(
    jd_text: str,
    role_or_slug: str,
    *,
    title: str = "",
) -> JDCompetencyProfile:
    """Detect which O*NET/ESCO competencies and evidence sources apply to a JD."""
    std = resolve_role_standard(role_or_slug)
    combined = f"{title}\n{jd_text}".strip()

    mentioned: list[str] = []
    must_haves: list[str] = []

    sentences = [s.strip() for s in re.split(r"[\n.;]+", combined) if s.strip()]
    for comp_id in std.core_competencies:
        cluster = COMPETENCY_CLUSTERS[comp_id]
        if any(phrase_in_text(cue, combined) for cue in cluster.jd_cues):
            mentioned.append(comp_id)
            in_req_sentence = any(
                _REQUIRED_CONTEXT_RE.search(sent)
                and any(phrase_in_text(cue, sent) for cue in cluster.jd_cues)
                for sent in sentences
            )
            if in_req_sentence and comp_id != "communication_stakeholder":
                must_haves.append(comp_id)

    if len(mentioned) < 2:
        for comp_id in std.core_competencies:
            if comp_id not in mentioned:
                mentioned.append(comp_id)
            if len(mentioned) >= 2:
                break

    if not must_haves:
        non_soft = [c for c in mentioned if c != "communication_stakeholder"]
        must_haves = non_soft[:2]
    else:
        must_haves = must_haves[:MAX_MUST_HAVE]

    expected_sources: list[str] = list(std.default_evidence_sources)
    pub_cues = COMPETENCY_CLUSTERS["research_publications"].jd_cues
    if (
        "publications" not in expected_sources
        and any(phrase_in_text(cue, combined) for cue in pub_cues)
        and (
            std.onet_code == "25-1021.00"
            or phrase_in_text("publication", combined)
            or phrase_in_text("publications", combined)
            or phrase_in_text("neurips", combined)
            or phrase_in_text("icml", combined)
        )
    ):
        expected_sources.append("publications")

    if (
        "code_repos" not in expected_sources
        and std.onet_code != "25-1021.00"
        and any(
            phrase_in_text(p, combined)
            for p in (
                "python",
                "java",
                "go",
                "golang",
                "c++",
                "typescript",
                "javascript",
                "software",
                "code",
                "git",
                "kubernetes",
                "docker",
                "terraform",
                "pytorch",
            )
        )
    ):
        expected_sources.append("code_repos")

    if "certifications" not in expected_sources and any(
        phrase_in_text(p, combined)
        for p in ("certification", "certified", "cissp", "cka", "ckad", "clearance", "ts/sci")
    ):
        expected_sources.append("certifications")

    return JDCompetencyProfile(
        role_name=std.role_name,
        onet_code=std.onet_code,
        esco_code=std.esco_code,
        mentioned_competencies=tuple(mentioned),
        expected_must_haves=tuple(must_haves),
        expected_evidence_sources=tuple(dict.fromkeys(expected_sources)),
    )


def evaluate_rubric_quality(
    draft: RubricDraft,
    *,
    expected_sources: Sequence[str] | None = None,
    raw_posting_warnings: Sequence[str] | None = None,
) -> dict:
    """Compute structural, observability, evidence-source, and fairness checks."""
    dims = draft.dimensions
    dim_count = len(dims)
    weight_sum = sum(d.weight for d in dims)
    max_weight = max((d.weight for d in dims), default=0.0)
    must_have_count = sum(1 for d in dims if d.must_have)
    soft_mh_violations = sum(1 for d in dims if d.must_have and is_soft_skill_dimension(d))

    anchor_scores = [
        score_anchor_observability(anchor.description) for dim in dims for anchor in dim.anchors
    ]
    avg_anchor_obs = sum(anchor_scores) / len(anchor_scores) if anchor_scores else 0.0

    present_sources = sorted({src for dim in dims for src in dim.evidence_sources})
    exp_set = set(expected_sources or ())
    present_set = set(present_sources)
    evidence_aligned = exp_set.issubset(present_set) if exp_set else True
    evidence_recall = (len(exp_set & present_set) / len(exp_set)) if exp_set else 1.0

    fairness_warnings = [w for w in draft.warnings if w.startswith(FAIRNESS_PREFIX)]
    posting_warnings = [w for w in draft.warnings if w.startswith(POSTING_PREFIX)]
    raw_post_warnings = list(raw_posting_warnings or ())

    return {
        "dim_count": dim_count,
        "dim_count_valid": MIN_DIMENSIONS <= dim_count <= MAX_DIMENSIONS,
        "weight_sum": round(weight_sum, 4),
        "weight_sum_ok": abs(weight_sum - 1.0) <= 1e-3,
        "max_weight": round(max_weight, 4),
        "weight_balanced": max_weight <= MAX_WEIGHT + 1e-9,
        "must_have_count": must_have_count,
        "must_have_cap_ok": must_have_count <= MAX_MUST_HAVE,
        "soft_skill_must_have_violations": soft_mh_violations,
        "anchor_scores": anchor_scores,
        "anchor_observability": round(avg_anchor_obs, 4),
        "evidence_sources_present": present_sources,
        "evidence_source_aligned": evidence_aligned,
        "evidence_source_recall": round(evidence_recall, 4),
        "fairness_warnings": fairness_warnings,
        "posting_warnings": posting_warnings,
        "raw_posting_warnings": raw_post_warnings,
        "has_fairness_warning": bool(fairness_warnings),
        "has_posting_warning": bool(posting_warnings),
        "has_raw_posting_warning": bool(raw_post_warnings),
        "eeo_false_positive": bool(fairness_warnings or posting_warnings),
        "source": draft.source,
        "is_llm_source": draft.source == "llm",
    }
