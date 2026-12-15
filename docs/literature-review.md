# Literature Review

**CVere: Beyond Automation: Leveraging Agentic AI to Optimize Talent Acquisition Pipelines**

Final Year Design Project, Bachelor of Software Engineering, SEECS, NUST.
Team: Muhammad Musab Abdullah, Abdul Manan, Abdul Rehman. Advisor: Dr. Syed Imran Ali.
Co-advisor: Prof. Maajid Maqbool.

This review supports the [SRS](srs.md) and the [SDS](sds.md). It covers the five bodies of work
that CVere builds on and says, for each, what CVere takes from it and what it adds. The papers
were checked against their publisher or arXiv page on 15 December 2026; each entry in Section 8
carries the venue and, where one exists, the identifier.

## 1. Scope and method

CVere is a hiring pipeline that runs on a local language model. Its design touches five questions,
and each has its own literature:

1. How well do language models rank or score candidates, and in what architecture?
2. Do they treat groups of candidates fairly, and how is that measured?
3. How is the text of a CV extracted reliably from real documents?
4. How can a system that feeds untrusted documents to a model be attacked, and how is it defended?
5. How should several model calls be organised into an agentic system?

Sources were chosen when they were peer reviewed or came from an established preprint server and
bore directly on one of these questions. Papers on the same question are compared with what the
code in this repository does, so the review ends with a gap table (Section 7) instead of a
general survey.

## 2. Language models for resume screening

Lo et al. [1] propose a pipeline of four model agents: a resume extractor, an evaluator that is
given retrieved context (industry expertise, certifications, university rankings and company
hiring criteria), a summarizer and a score formatter. They compare the output with the ratings
of human recruiters on anonymised resumes. The framework scores and explains, but it neither
hides the name or institution from the model nor checks what a resume claims. CVere rebuilds this
framework as baseline B3 ([baseline verification](baseline-verification.md)) so that the
comparison is against a published design rather than against a simple prompt of our own.

Vaishampayan et al. [2] study how human raters and models rate the same resumes in an
observational study. Their findings are that human and model ratings are not interchangeable, that
prompt engineering such as chain of thought improves the quality of model ratings, and that the
model scores did not show larger group differences than the human scores. The first finding is
the reason CVere keeps a person as the decision maker: a model rating is evidence for a
recruiter, not a substitute. The second supports CVere's use of a rubric with anchored levels
instead of an open score.

What this work leaves open, and CVere addresses: the model is not shown a candidate's name or
institution, each claim in a score is tied to a passage of the CV, claims are checked against
public sources where that is possible, and a missing piece of evidence is reported as missing and
never counted as a failure.

## 3. Bias in language model hiring

Raghavan et al. [3] examine the public claims of vendors of algorithmic hiring tools and the
legal setting they work in, and find that what is published about how bias is measured or removed
is limited. This is the argument for CVere's fairness package: it reports its
method, its statistics and their limits ([fairness.md](fairness.md)).

Wilson and Caliskan [4] test embedding models on real resumes with names that signal race and
gender. They report that white associated names were preferred in 85.1% of the comparisons and
female associated names in 11.1% of them. The result is for embedding based
retrieval, which is a common first stage of screening tools. Iso et al. [5] study the same
question for model based job and resume matching and look at gender, race and education
together, which matters for CVere because the name, the university and the pronouns are the
three signals the blinding step removes.

For measurement, CVere uses the four fifths rule of the US Uniform Guidelines on Employee
Selection Procedures (29 CFR 1607.4(D), [14]) as a flag on selection rates, not as a legal test, and
hides any group with fewer than ten people. The name swap, the pronoun swap and the institution
swap probes follow the counterfactual design used in the audits above: change one signal and
check whether the output changes. CVere's blinding check shows that for 168 of 168 variants the
prompt the model receives is byte for byte the same.

## 4. CV parsing and document understanding

Two lines of work address turning a document into structured text. Layout aware models such as
LayoutLM [6] learn from text and its position on the page, which suits forms and invoices and
needs labelled training data. Conversion toolkits such as Docling [7] recover reading order,
tables and structure from PDFs without task specific training. Commercial CV parsers (Textkernel
and Affinda are two) offer the same service as a hosted API, which CVere cannot use because no
candidate data may leave the organisation's infrastructure.

CVere's parser (M3) therefore uses a deterministic extractor and a rule based section parser as
the base, and uses the small local model only to structure the text that the rules have already
cleaned. Every field the model returns must be found in the CV text, or it is removed, and the
rule based parser fills what the model leaves empty. This design is slower to build than a
trained layout model but it works on a CPU, needs no labelled data, never loses an application
when the model is down, and supports Urdu and right to left text, which the sources above do
not evaluate.

## 5. Prompt injection and untrusted documents

A system that gives untrusted text to a model can be steered by that text. Greshake et al. [8]
call this indirect prompt injection: instructions are hidden in data that an application
retrieves, and the model follows them as if the user had written them. A CV is a clear example,
since the candidate writes the document and a score is the prize. Liu et al. [9] formalise
prompt injection attacks and defences and benchmark them across models and tasks. Detection tools such as LLM Guard and Lakera Guard classify
prompts with a model of their own.

CVere's answer is to reduce what reaches the model. Text a human cannot see (tiny, off page, the
colour of the background, zero opacity, painted over) is found by rendering each page with and
without its text layer and comparing the pixels; instructions to the screening system are matched
by rules, including reworded and Urdu forms; both are replaced or removed from the text the model
reads and kept for the recruiter with a flag. Word files, images and links are checked before
anything is parsed. The controls and their limits are in [m3-security.md](m3-security.md). The
detection is rule based and was measured only on a synthetic set, so it is not presented as complete: the design also relies on the model only proposing, its answers being validated, and a person
deciding.

## 6. Agent orchestration

Yao et al. [10] interleave a model's reasoning with actions that gather information (ReAct),
the general idea of pairing a model with tools that check what it says. CVere does this in a
fixed order: the model proposes claims and levels, and program code checks them against the CV
and public sources. Du et al. [11] show that several model instances that debate an answer can improve
reasoning and factual accuracy over a single instance, at the price of more calls. Chen et al.
[12] present AgentVerse, which assembles a group of expert agents and adjusts the group while the
task runs. Fourney et al. [13] present Magentic-One, in which a lead agent plans, tracks progress
and re-plans while specialised agents act.

Two observations come out of CVere's own measurements. First, more calls did not buy a better
ranking on a 3B model: the rebuilt multi-agent baseline (B3) used 132 calls and ranked worse
than CVere's hybrid mode with 92 calls. Second, a critic loop and per dimension synthesis in the
rubric generator improved coverage and evidence alignment on a five JD slice, with two to three
times the latency ([evaluation README](../evaluation/README.md)). For that reason the optional M2
extensions are bounded (an iteration limit, a time budget, a monotonic guard that rejects a
worse revision) and are off by default. A supervisor based orchestration in the style of
[10], [12] and [13] is designed for the second semester ([Dynamic Agent Orchestration brief](project-plan.md#6-planned-work-for-the-second-semester)) and is not part of the system submitted for the Mid Defense.

## 7. Gap analysis

| Concern | What the sources provide | What CVere adds | Where it is |
|---|---|---|---|
| Multi agent resume scoring | Four agent pipeline with retrieval and explanation [1] | Rubric anchored levels, evidence spans, blinding, verification, no automatic rejection; compared with a rebuild of [1] | M4, M5, B3 |
| Rating quality | Model and human ratings differ; chain of thought helps [2] | Person decides; checklist and hybrid scoring; confidence per level | M4, M6 |
| Bias | Audits show name, race and gender effects [3], [4], [5] | Blinding of name, institution and pronouns checked byte for byte; swap probes; aggregate selection rates with small group suppression | M4, M9 |
| CV text extraction | Layout models [6], conversion toolkits [7], hosted parsers | Local rule first parser with model structuring, grounding, Urdu, OCR, Word and image input | M3 |
| Prompt injection | Attack and defence benchmarks [8], [9] | Hidden text by pixel comparison, rule and role based instruction detection, link blocking, upload safety checks, quarantine shown to the recruiter | M3 |
| Orchestration | ReAct, debate, group and lead agent designs [10] to [13] | Bounded hybrid rubric generation with a trace in the audit log; supervisor design planned | M2 |
| Local context | Hosted products in Pakistan (Rozee.pk's RozeeGPT, Mustakbil, Qureos) | Runs on the organisation's own machine; Urdu text; the decision stays with a person | whole system |

## 8. References

1. F. P.-W. Lo et al., "AI Hiring with LLMs: A Context-Aware and Explainable Multi-Agent Framework for Resume Screening," CVPR Workshops, 2025. arXiv:2504.02870.
2. S. Vaishampayan, H. Leary, Y. B. Alebachew, L. Hickman, B. Stevenor, W. Beck and C. Brown, "Human and LLM-Based Resume Matching: An Observational Study," Findings of the ACL: NAACL 2025. doi:10.18653/v1/2025.findings-naacl.270.
3. M. Raghavan, S. Barocas, J. Kleinberg and K. Levy, "Mitigating Bias in Algorithmic Hiring: Evaluating Claims and Practices," Proc. ACM FAT* 2020. arXiv:1906.09208.
4. K. Wilson and A. Caliskan, "Gender, Race, and Intersectional Bias in Resume Screening via Language Model Retrieval," Proc. AAAI/ACM Conference on AI, Ethics, and Society (AIES), 2024.
5. H. Iso, P. Pezeshkpour, N. Bhutani and E. Hruschka, "Evaluating Bias in LLMs for Job-Resume Matching: Gender, Race, and Education," Proc. NAACL 2025 Industry Track, pp. 672 to 683. doi:10.18653/v1/2025.naacl-industry.55.
6. Y. Xu, M. Li, L. Cui, S. Huang, F. Wei and M. Zhou, "LayoutLM: Pre-training of Text and Layout for Document Image Understanding," Proc. ACM KDD 2020. arXiv:1912.13318.
7. C. Auer et al., "Docling Technical Report," 2024. arXiv:2408.09869.
8. K. Greshake, S. Abdelnabi, S. Mishra, C. Endres, T. Holz and M. Fritz, "Not What You've Signed Up For: Compromising Real-World LLM-Integrated Applications with Indirect Prompt Injection," Proc. ACM Workshop on Artificial Intelligence and Security (AISec), 2023, pp. 79 to 90. arXiv:2302.12173.
9. Y. Liu, Y. Jia, R. Geng, J. Jia and N. Z. Gong, "Formalizing and Benchmarking Prompt Injection Attacks and Defenses," Proc. USENIX Security Symposium, 2024, pp. 1831 to 1847. arXiv:2310.12815.
10. S. Yao, J. Zhao, D. Yu, N. Du, I. Shafran, K. Narasimhan and Y. Cao, "ReAct: Synergizing Reasoning and Acting in Language Models," ICLR 2023. arXiv:2210.03629.
11. Y. Du, S. Li, A. Torralba, J. B. Tenenbaum and I. Mordatch, "Improving Factuality and Reasoning in Language Models through Multiagent Debate," Proc. ICML 2024, PMLR 235:11733 to 11763. arXiv:2305.14325.
12. W. Chen et al., "AgentVerse: Facilitating Multi-Agent Collaboration and Exploring Emergent Behaviors," ICLR 2024. arXiv:2308.10848.
13. A. Fourney et al., "Magentic-One: A Generalist Multi-Agent System for Solving Complex Tasks," 2024. arXiv:2411.04468.
14. US Equal Employment Opportunity Commission et al., "Uniform Guidelines on Employee Selection Procedures," 29 CFR Part 1607, 1978 (the four fifths rule is in 1607.4(D)).
