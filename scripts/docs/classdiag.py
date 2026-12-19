"""Class diagram for the SDS, read from docs/diagrams/src/class_main.mmd and drawn with Graphviz
at the printed size of a portrait page, so its text prints at 12 pt."""

import re
import subprocess

import config

SRC = config.DIAG + "src/class_main.mmd"
GROUPS = [
    ("Job runner (Platform)", ["JobRunner", "Handler", "JobContext", "Followup"]),
    (
        "Claims and verification (M4, M5)",
        ["Claim", "Corroboration", "Verifier", "VerificationResult"],
    ),
    ("Scoring (M4)", ["Aggregate", "DimensionOutcome", "Evidence"]),
    ("Ranking (M6)", ["CandidateInput", "DimInput"]),
    ("Interview kit (M7)", ["KitInput", "KitResult"]),
]
N, L = "#1F3864", "#DCE6F2"

text = open(SRC).read()
classes = {}
for name, body in re.findall(r"class (\w+) \{(.*?)\}", text, re.S):
    lines = [l.strip() for l in body.strip().split("\n") if l.strip()]
    classes[name] = lines
rels = re.findall(r'^\s*(\w+)(?: "([^"]+)")? (\S+) (?:"([^"]+)" )?(\w+)(?: : (.+))?$', text, re.M)


def node(name):
    lines = classes[name]
    stereo = [l for l in lines if l.startswith("<<")]
    attrs = [l[1:] for l in lines if l.startswith("+") and "(" not in l]
    ops = [l[1:] for l in lines if l.startswith("+") and "(" in l]
    head = (f"<i>«{stereo[0][2:-2]}»</i><br/>" if stereo else "") + f"<b>{name}</b>"
    rows = [f'<tr><td bgcolor="{L}" cellpadding="3">{head}</td></tr>']
    for part in (attrs, ops):
        if part:
            cell = "<br/>".join(part)
            rows.append(f'<tr><td align="left" balign="left" cellpadding="3">{cell}</td></tr>')
    return f'"{name}" [label=<<table border="1" cellborder="1" cellspacing="0" color="{N}">{"".join(rows)}</table>>];'


ARROW = {
    "..>": "style=dashed arrowhead=vee",
    "o--": "dir=back arrowtail=odiamond",
    "*--": "dir=back arrowtail=diamond",
    "-->": "arrowhead=vee",
}
L_ = [
    "digraph classes {",
    'graph [newrank=true rankdir=TB fontname="Liberation Serif" fontsize=13 nodesep=0.25 ranksep=0.35 ratio=fill size="6.4,9.0!" margin=0.02 pad=0.12 compound=true bgcolor=white];',
    'node [shape=plain fontname="Liberation Serif" fontsize=12.5];',
    'edge [fontname="Liberation Serif" fontsize=12 color="#44546A"];',
]
for i, (label, names) in enumerate(GROUPS):
    L_.append(
        f'subgraph cluster_{i} {{ label="{label}" labeljust=l style="rounded,dashed" color="{N}";'
    )
    L_ += [node(n) for n in names]
    L_.append("}")
for a, ma, op, mb, b, lab in rels:
    if op not in ARROW:
        continue
    extra = []
    if lab:
        extra.append(f'label=" {lab}"')
    if ma:
        extra.append(f'taillabel="{ma}"')
    if mb:
        extra.append(f'headlabel="{mb}"')
    L_.append(f'"{a}" -> "{b}" [{ARROW[op]} {" ".join(extra)}];')
# rows: job runner beside claims, then kit beside scoring and ranking
L_.append('{rank=same; "JobRunner"; "Verifier"; "Claim";}')
L_.append('{rank=same; "Handler"; "JobContext"; "VerificationResult"; "Corroboration";}')
L_.append('{rank=same; "Followup"; "KitInput";}')
L_.append('{rank=same; "Aggregate"; "Evidence"; "CandidateInput"; "KitResult";}')
L_.append('{rank=same; "DimensionOutcome"; "DimInput";}')
L_.append('"Followup" -> "Aggregate" [style=invis];')
L_.append("}")
open(config.DIAG + "class_main.dot", "w").write("\n".join(L_))
for fmt, x in (("png", ["-Gdpi=300"]), ("svg", [])):
    subprocess.run(
        ["dot", "-T" + fmt, *x, "class_main.dot", "-o", "class_main." + fmt],
        check=True,
        cwd=config.DIAG,
    )
print("ok", len(classes), "classes", len(rels), "relations")

# Graphviz leaves a black frame round the PNG when it scales to the page: paint it white.
from PIL import Image, ImageDraw  # noqa: E402

im = Image.open(config.DIAG + "class_main.png").convert("RGB")
dr = ImageDraw.Draw(im)
w, h = im.size
for box in ((0, 0, w, 6), (0, h - 6, w, h), (0, 0, 6, h), (w - 6, 0, w, h)):
    dr.rectangle(box, fill="white")
im.save(config.DIAG + "class_main.png")
