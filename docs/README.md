# Documentation

## Mid Defense submission (version 2.0)

The SRS, SDS and Test Plan submitted for the FYDP-I Mid Defense are in [submission/](submission/),
built from the repository by `python scripts/docs/build_all.py` (see `scripts/docs/config.py`).
The use cases and the test cases are also in [use-cases.md](use-cases.md) and
[test-cases.md](test-cases.md). Diagrams are in [diagrams/](diagrams/): the ER and module
dependency diagrams are drawn from the code by `python -m scripts.diagrams.from_code`; the
Mermaid sources of the other diagrams are in [diagrams/src/](diagrams/src/).

- [Software Requirements Specification](srs.md)
- [Software Design Specification](sds.md)
- [Literature review](literature-review.md)
- [Test plan](test-plan.md)
- [Traceability matrix](traceability.md)
- [Baseline implementation verification](baseline-verification.md): the MVS, the comparison systems B0 to B3 and the verification results
- [Project plan and progress](project-plan.md): team, milestones, tools, risks and the plan for the second semester
- [Fairness monitoring](fairness.md): the voluntary self-identification, the metrics and how to read them
- [M3 security](m3-security.md): prompt injection, hidden text and malicious links in CVs: the threat model, the controls, the tests and the known limits
- [Evaluation](../evaluation/README.md): method and measured results
- [Security](security.md): the threat model, the controls mapped to the OWASP Top 10, the security tests and checks, and the residual risks
- [Running with Docker](docker.md): PostgreSQL, Ollama, the API and the web app with docker compose, on the CPU or a GPU
- [Demo guide](demo-guide.md): the ten-minute G2 walkthrough on the synthetic demo data, and how to reset it
- [Privacy and data retention](privacy.md): what personal data is kept and why, who sees it, retention, candidate rights and the anonymisation rules
