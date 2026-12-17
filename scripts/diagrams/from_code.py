"""Draw design diagrams from the code, so that they cannot drift from it.

    python -m scripts.diagrams.from_code            # writes docs/diagrams/*.dot, .svg and .png

* ER diagrams: read from the SQLAlchemy metadata in backend/app/models.py (tables, columns,
  primary and foreign keys, one-to-many links).
* Module dependency diagram: read from the import statements of backend/app and agents/.

Graphviz (`dot`) must be on the PATH.
"""

from __future__ import annotations

import ast
import json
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
        "Interview plan and booking (M7)",
        [
            "jobs",
            "users",
            "job_interviewers",
            "interview_stages",
            "interview_stage_interviewers",
            "interview_slots",
        ],
    ),
    "er_interview_bookings": (
        "Invitations, bookings, kits and scorecards (M7)",
        [
            "applications",
            "interview_stages",
            "users",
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
    """detailed: the key columns (PK, FK) and the number of other columns; the full column
    list is in the data dictionary of the SDS. Not detailed: the table name only."""
    head = (
        f'<tr><td bgcolor="{NAVY}" colspan="2">'
        f'<font color="white"><b>{table.name}</b></font></td></tr>'
    )
    rows = []
    if detailed:
        keys = [c for c in table.columns if c.primary_key or c.foreign_keys]
        for col in keys:
            key = "PK" if col.primary_key else "FK"
            rows.append(
                f'<tr><td align="left"><b>{col.name}</b></td><td align="left"><font color="#555555">'
                f"{key}</font></td></tr>"
            )
        other = len(table.columns) - len(keys)
        if other:
            rows.append(
                f'<tr><td colspan="2" align="left"><font color="#555555"><i>+ {other} more columns</i>'
                "</font></td></tr>"
            )
    bg = "white" if focus else "#F2F2F2"
    return (
        f'"{table.name}" [shape=plain label=<<table border="0" cellborder="1" cellspacing="0" '
        f'cellpadding="4" bgcolor="{bg}">{head}{"".join(rows)}</table>>];'
    )


def data_dictionary() -> Path:
    """Every table with all its columns, for the data dictionary table of the SDS."""
    rows = []
    for t in _metadata().sorted_tables:
        rows.append(
            {
                "table": t.name,
                "pk": [c.name for c in t.columns if c.primary_key],
                "fk": [
                    f"{c.name} -> {next(iter(c.foreign_keys)).column.table.name}"
                    for c in t.columns
                    if c.foreign_keys
                ],
                "columns": [
                    f"{c.name} ({_type(c)})"
                    for c in t.columns
                    if not (c.primary_key or c.foreign_keys)
                ],
            }
        )
    path = OUT / "data_dictionary.json"
    path.write_text(json.dumps(rows, indent=1), encoding="utf-8")
    return path


def _edges(tables, labels: bool = True) -> list[str]:
    names = {t.name for t in tables}
    out = []
    for t in tables:
        for col in t.columns:
            for fk in col.foreign_keys:
                parent = fk.column.table.name
                if parent in names and parent != t.name:
                    label = (
                        f'label=" {col.name} " fontsize=13 fontcolor="#1F3864"' if labels else ""
                    )
                    out.append(
                        f'"{parent}" -> "{t.name}" [arrowhead=crow arrowtail=tee dir=both {label}];'
                    )
    return out


def _dot(
    name: str,
    title: str,
    body: list[str],
    rankdir: str = "LR",
    ranksep: float = 0.6,
    fontsize: int = 10,
) -> Path:
    src = "\n".join(
        [
            f"digraph {name} {{",
            f'  graph [rankdir={rankdir} fontname="{FONT}" fontsize=16 labelloc=t '
            f'label="{title}" nodesep=0.35 ranksep={ranksep} splines=true];',
            f'  node [fontname="{FONT}" fontsize={fontsize}];',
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
            [_table_node(t, detailed=False) for t in tables] + _edges(tables, labels=False),
            fontsize=18,
            ranksep=0.45,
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
        made.append(_dot(name, title, nodes + _edges(ts), fontsize=14))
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


def dependency_edges() -> dict[tuple[str, str], int]:
    """Imports between the diagram's nodes: (importing node, imported node) -> number of imports."""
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
    return edges


LAYER_OF = {label: layer for layer, nodes in LAYERS.items() for label in nodes}
_ORDER = list(LAYERS)


def _one_line(label: str) -> str:
    return label.split("\n")[0]


def dependency_overview(edges: dict[tuple[str, str], int]) -> Path:
    """One box per layer listing its parts; one arrow per pair of layers, labelled with the
    number of imports. Arrows that point upwards (a lower layer importing a higher one) are
    dashed. Imports inside a layer are written under the layer's name."""
    agg: dict[tuple[str, str], int] = {}
    inner: dict[str, int] = {}
    for (a, b), n in edges.items():
        la, lb = LAYER_OF[a], LAYER_OF[b]
        if la == lb:
            inner[la] = inner.get(la, 0) + n
        else:
            agg[(la, lb)] = agg.get((la, lb), 0) + n
    body = [
        'node [shape=box style="rounded,filled" fillcolor="#DCE6F2" color="#1F3864" '
        'fontsize=17 margin="0.25,0.15"];',
        'edge [fontsize=16 color="#1F3864" fontcolor="#1F3864" penwidth=1.6 arrowsize=1.1];',
    ]
    for i, (layer, nodes) in enumerate(LAYERS.items()):
        parts = "<BR/>".join(_one_line(n) for n in nodes)
        extra = (
            f'<BR/><FONT POINT-SIZE="14"><I>{inner[layer]} imports inside the layer</I></FONT>'
            if layer in inner
            else ""
        )
        body.append(
            f'L{i} [label=<<B>{layer}</B><BR/><FONT POINT-SIZE="15">{parts}</FONT>{extra}>];'
        )
    for (la, lb), n in sorted(
        agg.items(), key=lambda kv: (_ORDER.index(kv[0][0]), _ORDER.index(kv[0][1]))
    ):
        ia, ib = _ORDER.index(la), _ORDER.index(lb)
        up = ib < ia
        style = " style=dashed constraint=false" if up else ""
        skip = " constraint=false" if ib - ia > 1 else ""
        word = "import" if n == 1 else "imports"
        body.append(f'L{ia} -> L{ib} [label="  {n} {word}  "{style}{skip}];')
    return _dot(
        "module_dependencies",
        "Module dependencies by layer (from the import statements)",
        body,
        rankdir="TB",
        ranksep=0.9,
    )


def dependency_detail(edges: dict[tuple[str, str], int], layer: str, name: str, title: str) -> Path:
    """The parts of one layer on the left and everything they import on the right."""
    src = [n for n in LAYERS[layer]]
    mine = {(a, b): n for (a, b), n in edges.items() if a in src}
    dst = [n for lay in LAYERS.values() for n in lay if any(b == n for _, b in mine)]
    body = [
        'node [shape=box style="rounded,filled" fillcolor=white color="#1F3864" fontsize=16 '
        'margin="0.2,0.1"];',
        'edge [fontsize=14 color="#1F3864" fontcolor="#1F3864" penwidth=1.3];',
        f'subgraph cluster_s {{ label="{layer}" style="rounded,filled" fillcolor="{LIGHT}" '
        f'color="{NAVY}" fontsize=18;',
        *(f'  "s:{n}" [label="{_one_line(n)}"];' for n in src),
        "}",
        'subgraph cluster_d { label="imports from" style="rounded" color="#7F7F7F" fontsize=18;',
        *(f'  "d:{n}" [label="{_one_line(n)}\\n({LAYER_OF[n].lower()})"];' for n in dst),
        "}",
    ]
    for (a, b), n in sorted(
        mine.items(), key=lambda kv: (src.index(kv[0][0]), dst.index(kv[0][1]))
    ):
        body.append(f'"s:{a}" -> "d:{b}" [label="{n}" headlabel="" ];')
    return _dot(name, title, body, rankdir="LR", ranksep=2.2)


def dependency_table(edges: dict[tuple[str, str], int]) -> Path:
    rows = [
        {
            "from": _one_line(a),
            "from_layer": LAYER_OF[a],
            "to": _one_line(b),
            "to_layer": LAYER_OF[b],
            "imports": n,
        }
        for (a, b), n in sorted(
            edges.items(),
            key=lambda kv: (_ORDER.index(LAYER_OF[kv[0][0]]), kv[0][0], -kv[1]),
        )
    ]
    path = OUT / "module_dependencies.json"
    path.write_text(json.dumps(rows, indent=1), encoding="utf-8")
    return path


def dependency_diagrams() -> list[Path]:
    edges = dependency_edges()
    dependency_table(edges)
    return [
        dependency_overview(edges),
        dependency_detail(
            edges,
            "Agent layer",
            "module_dependencies_agents",
            "Agent layer: what each agent imports",
        ),
    ]


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    data_dictionary()
    for path in [*er_diagrams(), *dependency_diagrams()]:
        render(path)
        print(path.with_suffix(".svg").relative_to(ROOT))


if __name__ == "__main__":
    main()
