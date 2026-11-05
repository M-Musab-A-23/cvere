"""B2, a single model call: the full CV text and the rubric in one prompt, asking for a level 1-5
or null per dimension and an overall score 0-100, as JSON.

Nothing of CVere's pipeline is used: no parsing agents, no claims, no blinding, no verification,
no evidence features. Temperature 0.1 and at most two attempts; the second attempt says what was
wrong with the first answer. This isolates what the pipeline adds over "just ask the model".
"""

from __future__ import annotations

from .common import ask_json, check_levels_and_score, rubric_text

SYSTEM = (
    "You are an experienced technical recruiter screening CVs against a scoring rubric. "
    "Answer with JSON only."
)


def build_prompt(cv: str, job: str, dimensions: list[dict]) -> str:
    keys = [d["key"] for d in dimensions]
    example = ", ".join(f'"{k}": <1-5 or null>' for k in keys)
    return (
        f"Job posting:\n{job}\n\n"
        f"Scoring rubric. Each dimension has five levels:\n{rubric_text(dimensions)}\n\n"
        f"CV:\n{cv}\n\n"
        "Rate the candidate on every dimension of the rubric, using only what the CV says. Give "
        "the level (a whole number 1-5) whose description fits the CV best, or null if the CV "
        "gives no evidence at all for that dimension. Then give an overall score from 0 to 100 "
        "for how well the candidate fits the job.\n\n"
        f"Use the dimension keys exactly ({', '.join(keys)}). Answer with this JSON only:\n"
        f'{{"levels": {{{example}}}, "overall": <0-100>}}'
    )


class SingleCallBaseline:
    name = "b2"
    description = "One model call with the full CV text and the rubric (levels and overall score)"
    has_levels = True
    uses_model = True

    def __init__(self, job: str, dimensions: list[dict], corpus: list[str], model: str = ""):
        self.job = job
        self.dimensions = dimensions
        self.keys = [d["key"] for d in dimensions]
        self.model = model

    def evaluate(self, text: str) -> dict:
        answer, attempts = ask_json(
            build_prompt(text, self.job, self.dimensions),
            SYSTEM,
            lambda data: check_levels_and_score(data, self.keys),
        )
        return {"score": answer["overall"], "levels": answer["levels"], "attempts": attempts}
