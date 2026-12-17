"""Draw design diagrams from the code, so that they cannot drift from it.

    python -m scripts.diagrams.from_code            # writes docs/diagrams/*.dot, .svg and .png

* ER diagrams: read from the SQLAlchemy metadata in backend/app/models.py (tables, columns,
  primary and foreign keys, one-to-many links).
* Module dependency diagram: read from the import statements of backend/app and agents/.

Graphviz (`dot`) must be on the PATH.
"""

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs" / "diagrams"
sys.path.insert(0, str(ROOT))

NAVY = "#1F3864"
LIGHT = "#DCE6F2"
FONT = "Times-Roman"

# Tables grouped by the stage of the pipeline they serve.
DOMAINS: dict[str, tuple[str, list[str]]] = {
    "er_jobs_applications": (
        "Jobs, rubrics, applications and CV data (M1, M2, M3)",
        ["jobs", "rubrics", "candidates", "applications", "profiles", "demographic_responses"],
    ),
    "er_screening_ranking": (
        "Verification, assessment and ranking (M4, M5, M6)",
        [
            "applications",
            "verifications",
            "evidence_records",
            "assessments",
            "dimension_scores",
            "rubrics",
            "ranking_snapshots",
            "shortlist_decisions",
            "jobs",
        ],
    ),
    "er_interviews": (
        "Interviews (M7)",
        [
            "jobs",
            "applications",
            "users",
            "job_interviewers",
            "interview_stages",
            "interview_stage_interviewers",
            "interview_invitations",
            "interview_slots",
            "interview_bookings",
            "interview_kits",
            "scorecards",
        ],
    ),
    "er_decisions_platform": (
        "Decisions, offers, feedback and platform (M8, M10, queue)",
        [
            "applications",
            "users",
            "decisions",
            "offers",
            "candidate_feedback",
            "review_requests",
            "notes",
            "sessions",
            "audit_log",
            "queue_jobs",
        ],
    ),
}


def _metadata():
    from backend.app import models

    return models.Base.metadata


def _type(col) -> str:
    try:
        name = col.type.compile()
    except Exception:  # noqa: BLE001 - a dialect specific type
        name = type(col.type).__name__
    return name.split("(")[0].lower()


def _table_node(table, detailed: bool, focus: bool = True) -> str:
    head = (
        f'<tr><td bgcolor="{NAVY}" colspan="2">'
        f'<font color="white"><b>{table.name}</b></font></td></tr>'
    )
    rows = []
    if detailed:
        for col in table.columns:
            key = "PK" if col.primary_key else ("FK" if col.foreign_keys else "")
            label = f"<b>{col.name}</b>" if key else col.name
            rows.append(
                f'<tr><td align="left">{label}</td><td align="left"><font color="#555555">'
                f"{key + ' ' if key else ''}{_type(col)}</font></td></tr>"
            )
    else:
        rows.append(
            f'<tr><td colspan="2"><font color="#555555">'
            f"{len(table.columns)} columns</font></td></tr>"
        )
    bg = "white" if focus else "#F2F2F2"
    return (
        f'"{table.name}" [shape=plain label=<<table border="0" cellborder="1" cellspacing="0" '
        f'cellpadding="3" bgcolor="{bg}">{head}{"".join(rows)}</table>>];'
    )


def _edges(tables) -> list[str]:
    names = {t.name for t in tables}
    out = []
    for t in tables:
        for col in t.columns:
            for fk in col.foreign_keys:
                parent = fk.column.table.name
                if parent in names and parent != t.name:
                    out.append(
                        f'"{parent}" -> "{t.name}" [arrowhead=crow arrowtail=tee dir=both '
                        f'label=" {col.name} " fontsize=9];'
                    )
    return out


def _dot(name: str, title: str, body: list[str], rankdir: str = "LR", ranksep: float = 0.6) -> Path:
    src = "\n".join(
        [
            f"digraph {name} {{",
            f'  graph [rankdir={rankdir} fontname="{FONT}" fontsize=16 labelloc=t '
            f'label="{title}" nodesep=0.35 ranksep={ranksep} splines=true];',
            f'  node [fontname="{FONT}" fontsize=10];',
            f'  edge [fontname="{FONT}" color="#555555"];',
            *("  " + line for line in body),
            "}",
        ]
    )
    path = OUT / f"{name}.dot"
    path.write_text(src, encoding="utf-8")
    return path


def render(dot_path: Path) -> None:
    for fmt, extra in (("svg", []), ("png", ["-Gdpi=170"])):
        subprocess.run(
            ["dot", f"-T{fmt}", *extra, str(dot_path), "-o", str(dot_path.with_suffix("." + fmt))],
            check=True,
        )


def er_diagrams() -> list[Path]:
    md = _metadata()
    tables = list(md.sorted_tables)
    made = [
        _dot(
            "er_overview",
            f"Database overview: {len(tables)} tables (from backend/app/models.py)",
            [_table_node(t, detailed=False) for t in tables] + _edges(tables),
        )
    ]
    by_name = {t.name: t for t in tables}
    for name, (title, members) in DOMAINS.items():
        ts = [by_name[n] for n in members]
        own = set(members[1:]) if name != "er_jobs_applications" else set(members)
        nodes = [
            _table_node(t, detailed=True, focus=(t.name in own or len(own) == len(members)))
            for t in ts
        ]
        made.append(_dot(name, title, nodes + _edges(ts)))
    return made


# Nodes of the dependency diagram: a label and the modules it stands for, by layer.
LAYERS: dict[str, dict[str, list[str]]] = {
    "API layer": {"routers (27 routers)": ["backend.app.routers"]},
    "Service layer": {
        "pipeline services\nparse, verify, assess, rank, shortlist": [
            "backend.app.parse_service",
            "backend.app.verification_service",
            "backend.app.assessment_service",
            "backend.app.ranking_service",
            "backend.app.shortlist_service",
        ],
        "job queue\nqueue, worker, handlers": [
            "backend.app.queue_service",
            "backend.app.worker",
            "backend.app.handlers",
        ],
        "interview services\nkits, scheduling, scorecards": [
            "backend.app.interview_service",
            "backend.app.scheduling_service",
            "backend.app.scorecard_service",
        ],
        "decision services\ndecisions, offers, feedback, reviews": [
            "backend.app.decision_service",
            "backend.app.offer_service",
            "backend.app.feedback_service",
            "backend.app.review_service",
        ],
        "fairness and retention": ["backend.app.fairness", "backend.app.retention_service"],
    },
    "Agent layer": {
        f"agents/{n}": [f"agents.{n}"]
        for n in (
            "rubric",
            "parsing",
            "verification",
            "assessment",
            "ranking",
            "interview",
            "decision",
        )
    },
    "Platform layer": {
        "models and db": ["backend.app.models", "backend.app.db"],
        "model client (Ollama)": ["backend.app.llm", "agents.llm"],
        "auth, access, audit": ["backend.app.auth", "backend.app.access", "backend.app.audit"],
        "file safety and storage": [
            "backend.app.storage",
            "backend.app.pdf_safety",
            "backend.app.docx_safety",
            "backend.app.image_cv",
        ],
    },
}
_NODE_OF = {
    mod: label for layer in LAYERS.values() for label, mods in layer.items() for mod in mods
}


def _module_of(path: Path) -> str:
    rel = path.relative_to(ROOT).with_suffix("")
    return ".".join(rel.parts).removesuffix(".__init__")


def _group(module: str) -> str | None:
    best = None
    for mod in _NODE_OF:
        if (module == mod or module.startswith(mod + ".")) and (
            best is None or len(mod) > len(best)
        ):
            best = mod
    return _NODE_OF[best] if best else None


def dependency_diagram() -> Path:
    edges: dict[tuple[str, str], int] = {}
    files = [
        p
        for base in ("backend/app", "agents")
        for p in (ROOT / base).rglob("*.py")
        if "tests" not in p.parts and "__pycache__" not in p.parts
    ]
    for path in files:
        src_group = _group(_module_of(path))
        if not src_group:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            targets: list[str] = []
            if isinstance(node, ast.ImportFrom) and node.module:
                base = node.module
                if node.level:
                    parts = (
                        _module_of(path).split(".")[: -node.level]
                        if path.name != "__init__.py"
                        else _module_of(path).split(".")[: -(node.level - 1) or None]
                    )
                    base = ".".join([*parts, node.module])
                targets = [base] + [f"{base}.{a.name}" for a in node.names]
            elif isinstance(node, ast.Import):
                targets = [a.name for a in node.names]
            for t in targets:
                dst = _group(t)
                if dst and dst != src_group:
                    edges[(src_group, dst)] = edges.get((src_group, dst), 0) + 1
                    break
    body = ["newrank=true;"]
    for i, (layer, nodes) in enumerate(LAYERS.items()):
        body.append(
            f'subgraph cluster_{i} {{ label="{layer}" style="rounded,filled" '
            f'fillcolor="{LIGHT}" color="{NAVY}" fontsize=13;'
        )
        for label in nodes:
            body.append(f'  "{label}" [shape=box style="rounded,filled" fillcolor=white];')
        body.append("}")
    # Invisible edges stack the layers top to bottom; the real edges do not move them.
    layer_nodes = [list(nodes) for nodes in LAYERS.values()]
    for upper, lower in zip(layer_nodes, layer_nodes[1:], strict=False):
        body.append(f'"{upper[0]}" -> "{lower[len(lower) // 2]}" [style=invis weight=20];')
        for a, b in zip(lower, lower[1:], strict=False):
            body.append(f'"{a}" -> "{b}" [style=invis weight=5];')
        body.append("{ rank=same; " + " ".join(f'"{n}";' for n in lower) + " }")
    for (a, b), n in sorted(edges.items()):
        body.append(
            f'"{a}" -> "{b}" [constraint=false penwidth={min(0.7 + n / 8, 3.5):.1f} '
            f'tooltip="{n} imports"];'
        )
    return _dot(
        "module_dependencies",
        "Module dependencies (from the import statements)",
        body,
        rankdir="TB",
        ranksep=1.6,
    )


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for path in [*er_diagrams(), dependency_diagram()]:
        render(path)
        print(path.with_suffix(".svg").relative_to(ROOT))


if __name__ == "__main__":
    main()
