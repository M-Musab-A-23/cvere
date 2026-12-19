import config  # noqa: F401  (sets the paths)
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import meta
import stats
import tc
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

plt.rcParams["font.family"] = "DejaVu Serif"
for f in ["Liberation Serif", "Times New Roman"]:
    from matplotlib import font_manager

    if any(f in x.name for x in font_manager.fontManager.ttflist):
        plt.rcParams["font.family"] = f
        break
N = "#1F3864"
L = "#DCE6F2"
G = "#F2F2F2"
T = "#14263B"
OUT = config.DIAG


def fig(w, h, k=1.0):
    """k below 1 draws the same layout on a smaller canvas, so the text is relatively larger."""
    f = plt.figure(figsize=(w * k, h * k))
    ax = f.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, w)
    ax.set_ylim(0, h)
    ax.axis("off")
    return f, ax


def band(ax, x, y, w, h, label, fill=L, dashed=False):
    ax.add_patch(
        FancyBboxPatch(
            (x, y),
            w,
            h,
            boxstyle="round,pad=0,rounding_size=0.12",
            fc=fill,
            ec=N,
            lw=1.4,
            ls="--" if dashed else "-",
        )
    )
    ax.text(
        x + 0.15,
        y + h - 0.12,
        label,
        ha="left",
        va="top",
        fontsize=11.5,
        fontweight="bold",
        color=N,
    )


def box(ax, x, y, w, h, title, body="", fill="white", head=None, fs=9.5):
    ax.add_patch(
        FancyBboxPatch(
            (x, y), w, h, boxstyle="round,pad=0,rounding_size=0.06", fc=fill, ec=N, lw=1.1
        )
    )
    if head:
        ax.add_patch(
            FancyBboxPatch(
                (x, y + h - 0.32),
                w,
                0.32,
                boxstyle="round,pad=0,rounding_size=0.06",
                fc=N,
                ec=N,
                lw=1.1,
            )
        )
        ax.text(
            x + w / 2,
            y + h - 0.16,
            title,
            ha="center",
            va="center",
            fontsize=fs + 0.5,
            fontweight="bold",
            color="white",
        )
        ty = y + h - 0.42
    else:
        ax.text(
            x + w / 2,
            y + h - 0.13,
            title,
            ha="center",
            va="top",
            fontsize=fs + 0.5,
            fontweight="bold",
            color=T,
        )
        ty = y + h - 0.42
    if body:
        ax.text(x + w / 2, ty, body, ha="center", va="top", fontsize=fs, color=T, linespacing=1.3)


def arrow(ax, p, q, label="", rad=0.0, style="-|>", ls="-"):
    ax.add_patch(
        FancyArrowPatch(
            p,
            q,
            arrowstyle=style,
            mutation_scale=13,
            color="#44546A",
            lw=1.2,
            ls=ls,
            connectionstyle=f"arc3,rad={rad}",
        )
    )
    if label:
        ax.text(
            (p[0] + q[0]) / 2 + 0.08,
            (p[1] + q[1]) / 2,
            label,
            fontsize=8.5,
            color="#44546A",
            ha="left",
            va="center",
            style="italic",
        )


def save(f, name):
    f.savefig(OUT + name + ".png", dpi=200)
    f.savefig(OUT + name + ".svg")
    plt.close(f)


# ---------- system context ----------
# Drawn at the printed size (the full text width of the SRS page), so every label prints at 12 pt.
W, H = 6.46, 5.65
f, ax = fig(W, H)
f.set_size_inches(W, H * 0.9)  # squeeze the layout vertically; the 12 pt text keeps its size
FS = 12


def ctx_label(x, y, text, ha="center"):
    ax.text(
        x,
        y,
        text,
        fontsize=FS,
        color=N,
        ha=ha,
        va="center",
        style="italic",
        linespacing=1.15,
        bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none"),
    )


def cbox(x, y, w, h, title, body="", fill="white"):
    """A box with its title (and body) centred vertically."""
    ax.add_patch(
        FancyBboxPatch(
            (x, y), w, h, boxstyle="round,pad=0,rounding_size=0.06", fc=fill, ec=N, lw=1.1
        )
    )
    if body:
        ax.text(
            x + w / 2,
            y + h / 2 + 0.13,
            title,
            ha="center",
            va="center",
            fontsize=FS + 1,
            fontweight="bold",
            color=T,
        )
        ax.text(
            x + w / 2,
            y + h / 2 - 0.16,
            body,
            ha="center",
            va="center",
            fontsize=FS,
            color=T,
            linespacing=1.15,
        )
    else:
        ax.text(
            x + w / 2,
            y + h / 2,
            title,
            ha="center",
            va="center",
            fontsize=FS + 1,
            fontweight="bold",
            color=T,
        )


people = [
    ("Candidate", "careers site,\nstatus link"),
    ("Recruiter", "workspace"),
    ("Interviewer", "kits,\nscorecards"),
    ("Admin", "approvals,\nfairness"),
]
pw = 1.5
for i, (who, use) in enumerate(people):
    x = 0.05 + i * (pw + 0.12)
    cbox(x, 5.05, pw, 0.5, who)
band(ax, 0.05, 1.25, 4.35, 3.15, "CVere (system boundary)")
for i, (who, use) in enumerate(people):
    x = 0.05 + i * (pw + 0.12)
    arrow(ax, (x + pw / 2, 5.05), (2.35 + i * 0.5, 4.0))
    ctx_label(x + pw / 2, 4.72, use)
cbox(0.3, 3.4, 3.85, 0.6, "React frontend")
cbox(0.3, 2.3, 3.85, 0.6, "FastAPI backend and workers")
arrow(ax, (1.2, 3.4), (1.2, 2.9), style="<|-|>")
ctx_label(2.6, 3.15, "REST JSON, session cookie, CSRF")
cbox(0.3, 1.4, 1.8, 0.55, "Database", fill=G)
cbox(2.35, 1.4, 1.8, 0.55, "Files (data/)", fill=G)
arrow(ax, (1.2, 2.3), (1.2, 1.95), style="<|-|>")
arrow(ax, (3.25, 2.3), (3.25, 1.95), style="<|-|>")
cbox(4.6, 3.2, 1.81, 0.95, "Ollama", "local model,\nsame machine", fill=G)
arrow(ax, (4.15, 2.6), (4.6, 3.45), style="<|-|>")
ctx_label(5.5, 2.75, "blinded prompts")
band(ax, 0.05, 0.05, 6.36, 1.0, "Online verification only (read only)", dashed=True)
for i, src in enumerate(["GitHub API", "Crossref", "arXiv", "Pages in the CV"]):
    cbox(0.2 + i * 1.56, 0.13, 1.46, 0.46, src)
arrow(ax, (3.6, 2.3), (5.0, 1.05), ls="--")
ctx_label(5.45, 1.62, "read only")
save(f, "context")

# ---------- architecture ----------
# Drawn at the printed size (a full portrait page of the SDS), so every label prints at 12 pt.
W = 6.46
FS = 12.2
LINE = FS * 1.3 / 72
PADT = 0.31  # band label above the boxes


def bh(n):  # height of a box with a title and n body lines
    return 0.38 + n * LINE + 0.06


BANDS = [  # label, rows of boxes: (title, body, width share), body lines
    (
        "Users (web browser)",
        [
            [
                ("Candidate", "no account: secret status link", 1),
                ("Staff", "Recruiter, Interviewer, Admin", 1),
            ]
        ],
        1,
    ),
    (
        "Presentation: React single page app",
        [
            [
                (
                    "Careers site and status page",
                    "open jobs, apply, book interview,\nanswer offer, give feedback",
                    1,
                ),
                (
                    "Recruiter workspace",
                    "dashboard, pipeline, candidates,\njobs, rubrics, ranking, interviews",
                    1,
                ),
            ]
        ],
        2,
    ),
    (
        "API: FastAPI",
        [
            [
                (
                    "27 routers",
                    "REST endpoints, Pydantic checks,\nslow work answered 202, queued",
                    1,
                ),
                ("Security", "session cookie, CSRF token, roles,\nlogin rate limits, headers", 1),
            ]
        ],
        2,
    ),
    (
        "Services",
        [
            [
                (
                    "Domain services",
                    "parse, verify, assess,\nrank, shortlist, interview,\ndecide, offer, feedback",
                    1.08,
                ),
                (
                    "Job queue (Platform)",
                    "queue_jobs table;\nmodel lane: parse, rubric,\nassess, kit; other lane",
                    1.08,
                ),
                ("Audit log", "every state\nchange, with\nthe actor", 0.84),
            ]
        ],
        3,
    ),
    (
        "Agents (blinded input)",
        [
            [
                ("M2 Rubric", "receiver, parser,\ncritic, lint", 1),
                ("M3 Parsing", "extract, OCR,\nquarantine", 1),
                ("M4 Assessment", "claims, blinding,\nscoring", 1),
                ("M5 Verification", "GitHub, Crossref,\narXiv, links", 1),
            ],
            [
                ("M6 Ranking", "bands, tiers,\nshortlist", 1),
                ("M7 Interview kit", "questions from\nblinded input", 1),
                ("M8 Decision", "packet, levels,\nbrief", 1),
                ("M9 Fairness", "selection rates,\nimpact ratio", 1),
            ],
        ],
        2,
    ),
    (
        "Data (organisation's machine)",
        [
            [
                ("File storage", "CVs, letters,\nprivate names", 1),
                ("Database", "SQLite or\nPostgreSQL 16", 1),
                ("Ollama", "qwen2.5:3b,\nself-hosted", 1),
                ("Public sources", "GitHub, arXiv,\nCrossref (read)", 1),
            ]
        ],
        2,
    ),
]
GAP_B, GAP_R, GAP_C, X0 = 0.07, 0.08, 0.08, 0.05
heights = [PADT + len(rows) * bh(n) + (len(rows) - 1) * GAP_R + 0.08 for _, rows, n in BANDS]
H = sum(heights) + GAP_B * (len(BANDS) - 1) + 0.04
f, ax = fig(W, H)
pos = {}
y = H - 0.02
for (label, rows, n), hb in zip(BANDS, heights):
    y -= hb
    ax.add_patch(
        FancyBboxPatch(
            (X0, y),
            W - 2 * X0,
            hb,
            boxstyle="round,pad=0,rounding_size=0.1",
            fc=G if label.startswith("Data") else L,
            ec=N,
            lw=1.3,
        )
    )
    ax.text(
        X0 + 0.12,
        y + hb - 0.08,
        label,
        ha="left",
        va="top",
        fontsize=FS,
        fontweight="bold",
        color=N,
    )
    top = y + hb - PADT
    agents = label.startswith("Agents")
    for row in rows:
        inner = W - 2 * X0 - 0.2 - GAP_C * (len(row) - 1)
        tot = sum(r[2] for r in row)
        x = X0 + 0.1
        for t, body, share in row:
            w = inner * share / tot
            box(ax, x, top - bh(n), w, bh(n), t, body, fill="white", head=agents, fs=FS)
            pos[t] = (x, top - bh(n), w, bh(n))
            x += w + GAP_C
        top -= bh(n) + GAP_R
    y -= GAP_B


def mid_b(t, dx=0.5):
    x, yy, w, h = pos[t]
    return (x + w * dx, yy)


def mid_t(t, dx=0.5):
    x, yy, w, h = pos[t]
    return (x + w * dx, yy + h)


def elabel(x, y, text, ha="left"):
    ax.text(
        x,
        y,
        text,
        fontsize=FS,
        color=N,
        ha=ha,
        va="center",
        style="italic",
        bbox=dict(boxstyle="round,pad=0.08", fc="white", ec="none"),
    )


def down(x, y0, y1, label=""):
    arrow(ax, (x, y0), (x, y1))
    if label:
        elabel(x + 0.07, y1 + 0.16, label)


def xr(t, dx):
    x, yy, w, h = pos[t]
    return x + w * dx


down(xr("Candidate", 0.9), mid_b("Candidate")[1], mid_t("Careers site and status page")[1])
down(xr("Staff", 0.5), mid_b("Staff")[1], mid_t("Recruiter workspace")[1])
down(
    xr("Careers site and status page", 0.8),
    mid_b("Careers site and status page")[1],
    mid_t("27 routers")[1],
    "HTTPS",
)
down(xr("Recruiter workspace", 0.5), mid_b("Recruiter workspace")[1], mid_t("Security")[1])
down(xr("Domain services", 0.7), mid_b("27 routers")[1], mid_t("Domain services")[1])
down(
    xr("M4 Assessment", 0.45),
    mid_b("Job queue (Platform)")[1],
    mid_t("M4 Assessment")[1],
    "run job",
)
yb = mid_b("M6 Ranking")[1] - 0.08  # bottom edge of the agents band
down(xr("Database", 0.7), yb, mid_t("Database")[1], "SQL")
down(xr("Ollama", 0.45), yb, mid_t("Ollama")[1], "prompts")
down(xr("Public sources", 0.35), yb, mid_t("Public sources")[1], "SSRF-safe")
print("architecture", W, round(H, 2))
save(f, "architecture")

# ---------- pipeline to tests ----------
# Drawn at the printed size (a full portrait page of the Test Plan), so the text prints at 12 pt.
import textwrap

pm = stats.per_module()
name = {m[0]: m[1] for m in meta.MODULES}
FS = 12.2
LINE = FS * 1.3 / 72
W = 6.46
LW = 1.42  # stage label column
GAPY = 0.06
X1 = LW + 0.17
FULL = W - 0.05 - X1
HALF = (FULL - 0.08) / 2
rows = [
    ("Stage 1\nJob posting", ["M1", "M2"], L),
    ("Stage 2\nApplication", ["M3"], L),
    ("Stage 3\nScreening", ["M4", "M5"], L),
    ("Stage 4\nShortlisting", ["M6"], L),
    ("Stages 5, 6\nInterviews", ["M7"], L),
    ("Stage 7\nDecision, offer", ["M8"], L),
    (None, ["M9", "M10"], G),
    (None, ["Platform", "Orchestration"], G),
]


def content(m, wide):
    v = pm[m]
    if m == "Orchestration":
        return (
            "Orchestration, 8 FR",
            "Dynamic agent orchestration",
            "planned for FYDP-II",
            "#595959",
        )
    title = f"{m}: {v['fr']} FR, {v['tests']} tests"
    if v["partial"]:
        st, col = f"{v['impl']} done, {v['partial']} partial (baseline)", "#9C5700"
    else:
        st, col = f"{v['tc_pass']} of {v['fr']} FR passed", "#1E6B34"
    return title, name[m], st, col


def wrapped(m, wide):
    t, nm, st, col = content(m, wide)
    return t, (nm if wide else textwrap.fill(nm, 24)), st, col


def row_h(ms):
    wide = len(ms) == 1
    n = max(wrapped(m, wide)[1].count("\n") + 1 for m in ms)
    return 0.42 + (n + 1) * LINE + 0.08, n


H = sum(row_h(ms)[0] + GAPY for _, ms, _ in rows) + 0.14
f, ax = fig(W, H)


def mbox(x, y, w, h, m, wide):
    t, nm, st, col = wrapped(m, wide)
    box(ax, x, y, w, h, t, nm, head=True, fs=FS)
    ty = y + h - 0.42 - (nm.count("\n") + 1) * LINE
    ax.text(x + w / 2, ty, st, ha="center", va="top", fontsize=FS, fontweight="bold", color=col)


def label(y, h, text, fill):
    ax.add_patch(
        FancyBboxPatch(
            (0.05, y), LW, h, boxstyle="round,pad=0,rounding_size=0.08", fc=fill, ec=N, lw=1.2
        )
    )
    ax.text(
        0.05 + LW / 2,
        y + h / 2,
        text,
        ha="center",
        va="center",
        fontsize=FS,
        fontweight="bold",
        color=N,
        linespacing=1.3,
    )


y = H - 0.03
cross_top = None
for i, (lab_, ms, fill) in enumerate(rows):
    h, _ = row_h(ms)
    if lab_ is None and cross_top is None:
        y -= 0.1
        ax.plot([0.05, W - 0.05], [y + 0.02, y + 0.02], color=N, lw=1.2, ls="--")
        y -= 0.04
        cross_top = y
    y -= h
    if lab_:
        label(y, h, lab_, fill)
    if len(ms) == 1:
        mbox(X1, y, FULL, h, ms[0], True)
    else:
        mbox(X1, y, HALF, h, ms[0], False)
        mbox(X1 + HALF + 0.08, y, HALF, h, ms[1], False)
    y -= GAPY
label(y + GAPY, cross_top - y - GAPY, "Cross-cutting\nmodules", G)
print("pipeline_tests", W, round(H, 2))
save(f, "pipeline_tests")
print("ok")
