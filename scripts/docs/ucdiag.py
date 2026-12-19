import subprocess

import config  # noqa: F401  (sets the paths)
import meta
from PIL import Image, ImageDraw

OUT = config.DIAG
# stick figure
S = 8
W, H = 60 * S, 110 * S
im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
d = ImageDraw.Draw(im)
c = (31, 56, 100, 255)
lw = 4 * S
d.ellipse([18 * S, 4 * S, 42 * S, 28 * S], outline=c, width=lw)
d.line([30 * S, 28 * S, 30 * S, 68 * S], fill=c, width=lw)
d.line([8 * S, 42 * S, 52 * S, 42 * S], fill=c, width=lw)
d.line([30 * S, 68 * S, 10 * S, 102 * S], fill=c, width=lw)
d.line([30 * S, 68 * S, 50 * S, 102 * S], fill=c, width=lw)
im.resize((60 * 2, 110 * 2), Image.LANCZOS).save(OUT + "actor.png")
INCLUDES = [("UC-01", "UC-02"), ("UC-09", "UC-12"), ("UC-14", "UC-15")]
HUM = {"Candidate", "Recruiter", "Interviewer", "Admin"}


def uc_actors(u):
    a = [u[2]] + [x.strip() for x in u[3].split(",") if x.strip()]
    return a


def norm(a):
    if a.startswith("Public sources"):
        return "Public sources"
    return a


def draw(name, title, ucs):
    left = []
    right = []
    for u in ucs:
        for a in map(norm, uc_actors(u)):
            (left if a in HUM else right).append(a)
    left = list(dict.fromkeys(left))
    right = list(dict.fromkeys(right))
    L = [
        "digraph uc {",
        f'graph [rankdir=LR fontname="Times-Roman" fontsize=15 labelloc=t label="{title}" nodesep=0.2 ranksep=0.9 splines=true ratio=fill size="6.4,9.1!" margin=0.05];',
        'node [fontname="Times-Roman" fontsize=12.5 margin="0.06,0.03"]; edge [arrowhead=none color="#44546A"];',
    ]
    for a in left:
        L.append(
            f'"{a}" [shape=plain label=<<table border="0" cellspacing="0" cellpadding="1"><tr><td fixedsize="true" width="44" height="80"><img src="actor.png" scale="true"/></td></tr><tr><td><font point-size="13">{a}</font></td></tr></table>>];'
        )
    for a in right:
        L.append(
            f'"{a}" [shape=box style="rounded,filled" fillcolor="#F2F2F2" color="#1F3864" label="«system»\\n{a}"];'
        )
    L.append(
        'subgraph cluster_sys { label="CVere" fontsize=16 style="rounded" color="#1F3864" penwidth=1.6;'
    )
    for u in ucs:
        lab = u[1].replace(" (planned)", "\\n(planned)")
        sty = "dashed" if "planned" in u[1] else "filled"
        L.append(
            f'"{u[0]}" [shape=ellipse style="{sty}" fillcolor="#DCE6F2" color="#1F3864" label="{u[0]}\\n{lab}"];'
        )
    L.append("}")
    L.append("{rank=min; " + " ".join(f'"{a}";' for a in left) + "}")
    if right:
        L.append("{rank=max; " + " ".join(f'"{a}";' for a in right) + "}")
    for u in ucs:
        acts = list(map(norm, uc_actors(u)))
        for a in acts:
            if a in HUM:
                L.append(f'"{a}" -> "{u[0]}";')
            else:
                L.append(f'"{u[0]}" -> "{a}";')
    for a, b in INCLUDES:
        if a in [u[0] for u in ucs] and b in [u[0] for u in ucs]:
            L.append(
                f'"{a}" -> "{b}" [style=dashed arrowhead=vee constraint=false label="«include»" fontsize=12 fontname="Times-Roman"];'
            )
    L.append("}")
    p = OUT + name + ".dot"
    open(p, "w").write("\n".join(L))
    for fmt, x in (("svg", []), ("png", ["-Gdpi=300"])):
        subprocess.run(
            ["dot", "-T" + fmt, *x, name + ".dot", "-o", name + "." + fmt], check=True, cwd=OUT
        )


U = {u[0]: u for u in meta.UC}
draw(
    "uc_stages_1_4",
    "Use case diagram: stages 1 to 4 (job posting to shortlisting)",
    [
        U[k]
        for k in [
            "UC-01",
            "UC-02",
            "UC-03",
            "UC-04",
            "UC-05",
            "UC-06",
            "UC-07",
            "UC-08",
            "UC-17",
            "UC-22",
        ]
    ],
)
draw(
    "uc_stages_5_7",
    "Use case diagram: stages 5 to 7 and cross-cutting",
    [
        U[k]
        for k in [
            "UC-09",
            "UC-10",
            "UC-11",
            "UC-12",
            "UC-13",
            "UC-14",
            "UC-15",
            "UC-16",
            "UC-18",
            "UC-19",
            "UC-20",
            "UC-21",
        ]
    ],
)
