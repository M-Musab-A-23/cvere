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
# Drawn at 11 x 8.2 inches so that it prints near full size on a landscape page: small canvas,
# large type. The cross-cutting concerns are a table in the SDS, next to this figure.
W, H = 11.0, 8.2
f, ax = fig(W, H)
FS = 9.2  # body text


def lbox(x, y, w, h, title, body="", fill="white", head=False):
    box(ax, x, y, w, h, title, body, fill=fill, head=head, fs=FS)


def elabel(x, y, text, ha="left"):
    ax.text(
        x,
        y,
        text,
        fontsize=9,
        color=N,
        ha=ha,
        va="center",
        style="italic",
        bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none"),
    )


LW = 7.55  # width of the layered stack
band(ax, 0.1, 7.05, LW, 1.05, "Users (web browser)")
lbox(1.0, 7.12, 2.6, 0.62, "Candidate", "no account: secret status link")
lbox(4.2, 7.12, 3.1, 0.62, "Staff", "Recruiter, Interviewer, Admin (roles)")
band(ax, 0.1, 5.55, LW, 1.35, "Presentation: React + TypeScript single page app")
lbox(
    0.25,
    5.63,
    3.55,
    0.92,
    "Careers site and status page",
    "open jobs, apply, book interview,\nanswer offer, feedback, self-identification",
)
lbox(
    3.95,
    5.63,
    3.55,
    0.92,
    "Recruiter workspace",
    "dashboard, pipeline board, candidate page,\njobs, rubric editor, ranking, interviews, admin",
)
band(ax, 0.1, 4.05, LW, 1.35, "API: FastAPI (HTTPS, JSON)")
lbox(
    0.25,
    4.13,
    3.55,
    0.92,
    "27 routers",
    "REST endpoints, Pydantic validation,\nslow work answered 202 and queued",
)
lbox(
    3.95,
    4.13,
    3.55,
    0.92,
    "Security",
    "session cookie and CSRF token, require_role,\nlogin rate limits, security headers",
)
band(ax, 0.1, 2.4, LW, 1.5, "Services")
lbox(
    0.25,
    2.48,
    2.55,
    1.07,
    "Domain services",
    "parse, verify, assess, rank,\nshortlist, interviews, decisions,\noffers, feedback, retention",
)
lbox(
    2.9,
    2.48,
    2.6,
    1.07,
    "Job queue (Platform)",
    "queue_jobs table, priorities;\nmodel lane: parse, rubric, assess, kit;\nother lane: verify, rank, expiry",
)
lbox(5.6, 2.48, 1.9, 1.07, "Audit log", "every state change,\nactor from the session")
band(ax, 0.1, 0.1, LW, 2.15, "Agents (blinded input, validated output)")
agents = [
    ("M2 Rubric", "receiver, parser,\ncritic, lint"),
    ("M3 Parsing", "extract, OCR,\nquarantine, links"),
    ("M4 Section agents", "claims, blinding,\nscoring"),
    ("M5 Verification", "GitHub, Crossref,\narXiv, links"),
    ("M6 Ranking", "bands, tiers,\nshortlist"),
    ("M7 Interview kit", "questions from\nblinded input"),
    ("M8 Decision", "packet, combined\nlevels, brief"),
    ("M9 Fairness", "selection rates,\nimpact ratio, Fisher"),
]
for i, (t, b) in enumerate(agents):
    r, c = divmod(i, 4)
    box(ax, 0.25 + c * 1.83, 1.1 - r * 0.92, 1.73, 0.8, t, b, head=True, fs=8.6)
band(ax, 7.85, 0.1, 3.05, 8.0, "Data and infrastructure\n(the organisation's machine)")
lbox(
    8.0,
    5.95,
    2.75,
    1.1,
    "Database",
    "SQLite or PostgreSQL 16\n29 tables\nAlembic migrations",
    fill=G,
)
lbox(
    8.0,
    4.45,
    2.75,
    1.1,
    "File storage",
    "CVs and offer letters\nrandom names, private\nsafety checked",
    fill=G,
)
lbox(
    8.0,
    2.95,
    2.75,
    1.1,
    "Ollama, qwen2.5:3b",
    "self-hosted model\none call at a time\nno external AI service",
    fill=G,
)
lbox(
    8.0,
    0.3,
    2.75,
    1.1,
    "Public sources (read only)",
    "GitHub API, Crossref, arXiv,\ncertificate pages",
    fill=G,
)
arrow(ax, (2.3, 7.12), (2.3, 6.55))
arrow(ax, (5.75, 7.12), (5.75, 6.55))
arrow(ax, (3.4, 5.63), (3.4, 5.05))
elabel(3.5, 5.47, "HTTPS")
arrow(ax, (5.75, 5.63), (5.75, 5.05))
arrow(ax, (1.5, 4.13), (1.5, 3.55))
arrow(ax, (2.8, 3.0), (2.9, 3.0))
arrow(ax, (4.6, 2.48), (4.6, 1.9))
elabel(4.7, 2.33, "run job")
arrow(ax, (7.65, 3.2), (8.0, 6.3))
elabel(7.75, 5.05, "SQL", ha="center")
arrow(ax, (7.65, 3.0), (8.0, 4.85))
arrow(ax, (7.65, 1.45), (8.0, 3.4))
elabel(7.75, 2.2, "blinded\nprompts", ha="center")
arrow(ax, (7.65, 0.7), (8.0, 0.85))
elabel(7.75, 0.45, "SSRF-safe", ha="center")
save(f, "architecture")

# ---------- pipeline to tests ----------
pm = stats.per_module()
name = {m[0]: m[1] for m in meta.MODULES}
W, H = 16, 7.6
f, ax = fig(W, H, k=0.74)
ax.text(
    W / 2,
    H - 0.2,
    "Pipeline stages, modules, requirements and tests (run of 17 December 2026)",
    ha="center",
    va="top",
    fontsize=15,
    fontweight="bold",
    color=N,
)
stages = [
    ("Stage 1", "Job posting", ["M1", "M2"]),
    ("Stage 2", "Application", ["M3"]),
    ("Stage 3", "Screening", ["M5", "M4"]),
    ("Stage 4", "Shortlisting", ["M6"]),
    ("Stages 5, 6", "Interviews", ["M7"]),
    ("Stage 7", "Decision and offer", ["M8"]),
]
sw = 2.45
gap = 0.17
x0 = 0.3


def mb(x, y, m, w=2.15):
    v = pm[m]
    import textwrap

    box(
        ax,
        x,
        y,
        w,
        1.55,
        m,
        f"{textwrap.fill(name[m], 24)}\n{v['fr']} FR  |  {v['tests']} tests",
        head=True,
        fs=8.6,
    )
    status = (
        f"{v['impl']} done, {v['partial']} partial"
        if v["partial"]
        else f"{v['tc_pass']} of {v['fr']} FR passed"
    )
    ax.text(
        x + w / 2,
        y + 0.18,
        status,
        ha="center",
        fontsize=9,
        fontweight="bold",
        color="#9C5700" if v["partial"] else "#1E6B34",
    )


for i, (s, t, ms) in enumerate(stages):
    x = x0 + i * (sw + gap)
    band(ax, x, 2.75, sw, 4.25, f"{s}\n{t}")
    for j, m in enumerate(ms):
        mb(x + 0.15, 4.6 - j * 1.75, m)
    if i:
        arrow(ax, (x - gap - 0.02, 5.3), (x + 0.02, 5.3))
band(ax, 0.3, 0.25, 15.4, 2.25, "Cross-cutting modules", fill=G, dashed=True)
for i, m in enumerate(["M9", "M10", "Platform"]):
    mb(0.6 + i * 2.5, 0.4, m)
o = pm["Orchestration"]
box(
    ax,
    8.4,
    0.4,
    3.6,
    1.55,
    "Orchestration (planned)",
    f"Dynamic agent orchestration\n\n{o['fr']} FR specified, FYDP-II\nacceptance tests written later",
    fill="white",
    head=True,
    fs=8.6,
)
tot_fr = sum(v["impl"] for v in pm.values())
tot_part = sum(v["partial"] for v in pm.values())
box(
    ax,
    12.3,
    0.4,
    3.2,
    1.55,
    "Totals (MVS)",
    f"{tot_fr} FR done, {tot_part} partial\n(rule-based baseline)\n33 NFR verified\n{sum(1 for t in tc.TCS if t['result'] != 'Planned')} test cases executed\n3,091 automated tests",
    fill="white",
    head=True,
    fs=8.6,
)
save(f, "pipeline_tests")
print("ok")
