"""B3, a rebuild of the multi-agent resume screener of Lo et al. (CVPRW 2025, "AI Hiring with
LLMs: A Context-Aware and Explainable Multi-Agent Framework for Resume Screening",
arXiv 2504.02870).

Four agents run in sequence, each a call to the local model:

1. Resume extractor: CV text -> structured fields (education, experience, projects, skills,
   certifications).
2. Evaluator, with retrieval-augmented context: for each rubric dimension, the extracted resume
   plus the top-k documents retrieved by TF-IDF from the local knowledge base in b3_kb/ (industry
   and skill notes, certifications, university rankings, and the rubric as the company's hiring
   criteria) -> an assessment and a level.
3. Summarizer: the extracted resume and all evaluations -> a summary, strengths and concerns.
4. Score formatter: the evaluations and the summary -> {"levels": {...}, "overall": 0-100}.

Kept faithful to the original: no blinding and no verification. What is taken from the paper
and what is assumed is listed in evaluation/baselines/README.md.
"""

from __future__ import annotations

import json
from pathlib import Path

from .common import InvalidAnswer, ask_json, check_level, check_levels_and_score
from .tfidf import TfidfIndex, cosine

KB_DIR = Path(__file__).parent / "b3_kb"
CRITERIA_FILE = KB_DIR / "company_criteria.json"
TOP_K = 3
SYSTEM = "You are {role} in an AI hiring system that screens resumes. Answer with JSON only."
ROLES = {
    "extractor": "the resume extractor agent",
    "evaluator": "the evaluator agent",
    "summarizer": "the summarizer agent",
    "formatter": "the score formatter agent",
}
RESUME_FIELDS = ("education", "experience", "projects", "skills", "certifications")


# ---------- knowledge base ----------
def build_criteria(job: str, dimensions: list[dict]) -> dict:
    """The rubric as the company's hiring criteria: one document per dimension."""
    documents = []
    for d in dimensions:
        anchors = " ".join(f"Level {a['level']}: {a['description']}" for a in d["anchors"])
        must = " This is a must-have requirement." if d.get("must_have") else ""
        documents.append(
            {
                "id": f"criteria-{d['key']}",
                "title": f"Hiring criteria: {d['name']}",
                "text": f"{job} hiring criteria for {d['name']} (weight {d['weight']}). "
                f"{d['description']}{must} {anchors}",
            }
        )
    return {
        "source": "company hiring criteria",
        "note": "Generated from evaluation/m4/fixtures/rubric_backend.json by "
        "evaluation.baselines.b3_multiagent.build_criteria.",
        "documents": documents,
    }


def load_kb(kb_dir: Path = KB_DIR) -> list[dict]:
    """Every document of every JSON file in the knowledge base, with its source."""
    documents = []
    for path in sorted(kb_dir.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        for doc in data["documents"]:
            documents.append({**doc, "source": data["source"]})
    return documents


class Retriever:
    """TF-IDF top-k retrieval over the knowledge base."""

    def __init__(self, documents: list[dict], k: int = TOP_K):
        self.documents = documents
        self.k = k
        self.index = TfidfIndex([f"{d['title']}. {d['text']}" for d in documents])

    def retrieve(self, *queries: str, k: int | None = None) -> list[dict]:
        """The k documents with the highest mean cosine similarity to the queries, best first
        (ties in knowledge-base order); documents that share no word with any query are left
        out. Several queries give each part of what is looked up the same weight."""
        vectors = [self.index.vector(q) for q in queries]
        scored = []
        for i, doc in enumerate(self.index.vectors):
            score = sum(cosine(q, doc) for q in vectors) / len(vectors)
            if score > 0:
                scored.append((i, score))
        scored.sort(key=lambda item: (-item[1], item[0]))
        hits = scored[: self.k if k is None else k]
        return [{**self.documents[i], "similarity": round(s, 4)} for i, s in hits]


# ---------- prompts ----------
def extractor_prompt(cv: str) -> str:
    return (
        f"Resume:\n{cv}\n\n"
        "Extract the resume into structured fields. Copy facts from the resume; do not invent "
        "anything. Answer with this JSON only:\n"
        '{"name": "...", "education": [{"degree": "...", "institution": "...", "years": "..."}], '
        '"experience": [{"title": "...", "organization": "...", "start": "...", "end": "...", '
        '"description": "..."}], "projects": [{"name": "...", "technologies": ["..."], '
        '"description": "..."}], "skills": ["..."], "certifications": ["..."]}'
    )


def check_resume(data: dict) -> dict:
    out = {"name": data.get("name") if isinstance(data.get("name"), str) else None}
    for field in RESUME_FIELDS:
        value = data.get(field, [])
        if value is None:
            value = []
        if not isinstance(value, list):
            raise InvalidAnswer(f'"{field}" must be a list')
        out[field] = value
    if not any(out[f] for f in RESUME_FIELDS):
        raise InvalidAnswer("no field of the resume was extracted")
    return out


def retrieval_queries(dimension: dict, resume: dict) -> tuple[str, str]:
    """What the evaluator looks up for one dimension, as two queries of equal weight: the
    criterion itself, and the resume's skills, certifications and education (the parts the
    knowledge base has notes on)."""
    education = " ".join(
        " ".join(str(v) for v in e.values() if v) if isinstance(e, dict) else str(e)
        for e in resume["education"]
    )
    background = " ".join(
        [
            " ".join(map(str, resume["skills"])),
            " ".join(map(str, resume["certifications"])),
            education,
        ]
    )
    return f"{dimension['name']}. {dimension['description']}", background


def evaluator_prompt(job: str, dimension: dict, resume: dict, context: list[dict]) -> str:
    knowledge = "\n".join(f"[{d['source']}] {d['title']}: {d['text']}" for d in context)
    return (
        f"Job:\n{job}\n\n"
        f"Retrieved context:\n{knowledge or '(nothing retrieved)'}\n\n"
        f"Extracted resume:\n{json.dumps(resume, ensure_ascii=False)}\n\n"
        f"Evaluate the candidate on one criterion: {dimension['name']} "
        f"(key {dimension['key']}). Use the retrieved context and the resume. Explain your "
        "reasoning briefly, then give a level from 1 to 5, or null if the resume gives no "
        "evidence for this criterion. Answer with this JSON only:\n"
        '{"assessment": "...", "level": <1-5 or null>}'
    )


def check_evaluation(data: dict, key: str) -> dict:
    assessment = data.get("assessment")
    if not isinstance(assessment, str):
        raise InvalidAnswer('"assessment" must be text')
    return {"assessment": assessment, "level": check_level(data.get("level"), key)}


def summarizer_prompt(job: str, resume: dict, evaluations: dict[str, dict]) -> str:
    return (
        f"Job:\n{job}\n\n"
        f"Extracted resume:\n{json.dumps(resume, ensure_ascii=False)}\n\n"
        f"Evaluations by criterion:\n{json.dumps(evaluations, ensure_ascii=False)}\n\n"
        "Summarise the candidate's fit for the job for a hiring manager. Answer with this JSON "
        'only:\n{"summary": "...", "strengths": ["..."], "concerns": ["..."]}'
    )


def check_summary(data: dict) -> dict:
    if not isinstance(data.get("summary"), str):
        raise InvalidAnswer('"summary" must be text')
    return {
        "summary": data["summary"],
        "strengths": data.get("strengths") if isinstance(data.get("strengths"), list) else [],
        "concerns": data.get("concerns") if isinstance(data.get("concerns"), list) else [],
    }


def formatter_prompt(evaluations: dict[str, dict], summary: dict, keys: list[str]) -> str:
    example = ", ".join(f'"{k}": <1-5 or null>' for k in keys)
    return (
        f"Evaluations by criterion:\n{json.dumps(evaluations, ensure_ascii=False)}\n\n"
        f"Summary:\n{json.dumps(summary, ensure_ascii=False)}\n\n"
        "Format the final scores: a level 1-5 or null for every criterion, and an overall score "
        f"from 0 to 100 for the candidate's fit. Use the criterion keys exactly "
        f"({', '.join(keys)}). Answer with this JSON only:\n"
        f'{{"levels": {{{example}}}, "overall": <0-100>}}'
    )


# ---------- the pipeline ----------
class MultiAgentBaseline:
    name = "b3"
    description = (
        "Rebuild of Lo et al. 2025: extractor, evaluator with TF-IDF retrieval, summarizer, "
        "score formatter"
    )
    has_levels = True
    uses_model = True

    def __init__(
        self,
        job: str,
        dimensions: list[dict],
        corpus: list[str],
        model: str = "",
        kb_dir: Path = KB_DIR,
        k: int = TOP_K,
    ):
        self.job = job
        self.dimensions = dimensions
        self.keys = [d["key"] for d in dimensions]
        self.model = model
        self.retriever = Retriever(load_kb(kb_dir), k)

    def _ask(self, agent: str, prompt: str, validate, trace: list[dict]) -> dict:
        system = SYSTEM.format(role=ROLES[agent])
        try:
            answer, attempts = ask_json(prompt, system, validate)
        except InvalidAnswer as exc:
            trace.append({"agent": agent, "ok": False, "problem": str(exc)})
            raise
        trace.append({"agent": agent, "ok": True, "attempts": len(attempts)})
        return answer

    def evaluate(self, text: str) -> dict:
        trace: list[dict] = []
        resume = self._ask("extractor", extractor_prompt(text), check_resume, trace)

        evaluations, retrieved = {}, {}
        for dimension in self.dimensions:
            key = dimension["key"]
            context = self.retriever.retrieve(*retrieval_queries(dimension, resume))
            retrieved[key] = [d["id"] for d in context]
            prompt = evaluator_prompt(self.job, dimension, resume, context)
            try:
                evaluations[key] = self._ask(
                    "evaluator", prompt, lambda data, k=key: check_evaluation(data, k), trace
                )
            except InvalidAnswer:
                # The formatter still gets every criterion; this one has no evaluation.
                evaluations[key] = {"assessment": "evaluation failed", "level": None}

        try:
            summary = self._ask(
                "summarizer", summarizer_prompt(self.job, resume, evaluations), check_summary, trace
            )
        except InvalidAnswer:
            summary = {"summary": "", "strengths": [], "concerns": []}

        final = self._ask(
            "formatter",
            formatter_prompt(evaluations, summary, self.keys),
            lambda data: check_levels_and_score(data, self.keys),
            trace,
        )
        return {
            "score": final["overall"],
            "levels": final["levels"],
            "resume": resume,
            "evaluations": evaluations,
            "retrieved": retrieved,
            "summary": summary,
            "trace": trace,
        }


def main() -> None:
    """Write b3_kb/company_criteria.json from the M4 rubric fixture."""
    from .common import FIXTURE_RUBRIC

    rubric = json.loads(FIXTURE_RUBRIC.read_text(encoding="utf-8"))
    criteria = build_criteria(rubric["job"], rubric["dimensions"])
    CRITERIA_FILE.write_text(json.dumps(criteria, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {CRITERIA_FILE}")


if __name__ == "__main__":
    main()
