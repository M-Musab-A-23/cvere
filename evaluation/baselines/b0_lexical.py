"""B0, lexical: TF-IDF cosine similarity between the job posting and the CV text. No model.

The idf weights come from the posting and every CV of the run, so a word every CV uses counts
little. The score is the cosine similarity x 100 (0-100); there are no rubric levels.
"""

from __future__ import annotations

from .tfidf import TfidfIndex, cosine


class LexicalBaseline:
    name = "b0"
    description = "TF-IDF cosine similarity, job posting against CV text (no model)"
    has_levels = False
    uses_model = False

    def __init__(self, job: str, dimensions: list[dict], corpus: list[str], model: str = ""):
        self.index = TfidfIndex([job, *corpus])
        self.job_vector = self.index.vector(job)

    def similarity(self, text: str) -> float:
        return cosine(self.job_vector, self.index.vector(text))

    def evaluate(self, text: str) -> dict:
        similarity = self.similarity(text)
        return {"score": round(similarity * 100, 1), "similarity": round(similarity, 4)}
