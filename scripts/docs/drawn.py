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


def fig(w, h):
    f = plt.figure(figsize=(w, h))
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


# ---------- architecture ----------
W, H = 16, 12.2
f, ax = fig(W, H)
ax.text(
    W / 2,
    H - 0.25,
    "CVere system architecture: layered, with an asynchronous agent pipeline",
    ha="center",
    va="top",
    fontsize=15,
    fontweight="bold",
    color=N,
)
# users
y = 10.6
band(ax, 0.3, y, 11.2, 1.0, "Users (web browser)", fill="white")
box(ax, 2.2, y + 0.1, 3.2, 0.62, "Candidate", "no account: secret status link", fs=9)
box(ax, 6.6, y + 0.1, 4.4, 0.62, "Staff", "Recruiter, Interviewer, Admin (roles)", fs=9)
# presentation
y = 9.0
band(ax, 0.3, y, 11.2, 1.35, "Presentation layer: React + TypeScript single page app")
box(
    ax,
    1.2,
    y + 0.12,
    4.9,
    0.88,
    "Careers site and status page",
    "open jobs, apply form, interview booking,\noffer answer, feedback, self-identification",
    fs=8.8,
)
box(
    ax,
    6.4,
    y + 0.12,
    4.9,
    0.88,
    "Recruiter workspace",
    "dashboard, pipeline board, candidate page, jobs,\nrubric editor, ranking, interviews, admin pages",
    fs=8.8,
)
# api
y = 7.45
band(ax, 0.3, y, 11.2, 1.3, "API layer: FastAPI (HTTPS, JSON)")
box(
    ax,
    1.2,
    y + 0.12,
    4.9,
    0.82,
    "27 routers",
    "REST endpoints, Pydantic validation,\nqueued work answered with 202",
    fs=8.8,
)
box(
    ax,
    6.4,
    y + 0.12,
    4.9,
    0.82,
    "Security",
    "session cookie and CSRF token, require_role,\nlogin rate limits, security headers",
    fs=8.8,
)
# services
y = 5.6
band(ax, 0.3, y, 11.2, 1.6, "Service layer")
box(
    ax,
    0.6,
    y + 0.12,
    3.9,
    1.08,
    "Domain services",
    "parse, verify, assess, rank,\nshortlist, interviews, scorecards,\ndecisions, offers, feedback, retention",
    fs=8.6,
)
box(
    ax,
    4.7,
    y + 0.12,
    3.7,
    1.08,
    "Job queue (Platform)",
    "queue_jobs table, priorities\nmodel lane: parse, rubric, assess, kit\nother lane: verify, rank, expire offers",
    fs=8.6,
)
box(
    ax, 8.6, y + 0.12, 2.7, 1.08, "Audit log", "every state change,\nactor from the session", fs=8.6
)
# agents
y = 2.75
band(ax, 0.3, y, 11.2, 2.55, "Agent layer: one package per task, blinded input, validated output")
ag = [
    ("M2 Rubric", "receiver, parser,\ncritic, lint"),
    ("M3 Parsing", "extract, OCR,\nquarantine, links"),
    ("M5 Verification", "GitHub, Crossref,\narXiv, links"),
    ("M4 Section agents", "claims, blinding,\nhybrid scoring"),
    ("M6 Ranking", "bands, tiers,\nshortlist"),
    ("M7 Interview kit", "questions from\nblinded input"),
    ("M8 Decision", "packet, combined\nlevels, brief"),
    ("M9 Fairness", "selection rates,\nimpact ratio, Fisher"),
]
for i, (t, b) in enumerate(ag):
    r, c = divmod(i, 4)
    box(ax, 0.6 + c * 2.72, y + 1.27 - r * 1.17, 2.5, 1.0, t, b, head=True, fs=8.5)
# infra
band(ax, 12.0, 2.75, 3.7, 7.6, "Data and infrastructure\n(organisation's machine)", fill="white")
box(
    ax,
    12.25,
    7.7,
    3.2,
    1.25,
    "Database",
    "SQLite or PostgreSQL 16\n29 tables\nAlembic migrations",
    fill=G,
    fs=8.8,
)
box(
    ax,
    12.25,
    6.05,
    3.2,
    1.25,
    "File storage",
    "CVs and offer letters\nrandom names, private\nsafety checked",
    fill=G,
    fs=8.8,
)
box(
    ax,
    12.25,
    4.4,
    3.2,
    1.25,
    "Ollama, qwen2.5:3b",
    "self hosted model\none call at a time\nno external AI service",
    fill=G,
    fs=8.8,
)
box(
    ax,
    12.25,
    3.0,
    3.2,
    1.0,
    "Public sources (read only)",
    "GitHub API, Crossref, arXiv",
    fill=G,
    fs=8.6,
)
# cross-cutting bottom
y = 0.3
band(ax, 0.3, y, 15.4, 2.1, "Cross-cutting concerns and where they are tested", fill=G, dashed=True)
cc = [
    ("Security", "CV quarantine, link blocking,\nSSRF-safe client, RBAC\n(security and M3 tests)"),
    ("Privacy", "local model only, demographics\nisolated, hashed tokens\n(static isolation test)"),
    ("Fairness", "blinding (168/168 identical),\nno automatic rejection\n(counterfactual checks)"),
    ("Reliability", "fallback for every model call,\nretries, restart recovery\n(queue tests)"),
    ("Quality", "CI gates, 95% coverage,\nmigrations on 2 databases\n(2,085 + 1,006 tests)"),
]
for i, (t, b) in enumerate(cc):
    box(ax, 0.55 + i * 3.05, y + 0.12, 2.85, 1.35, t, b, fs=8.4)
# arrows
arrow(ax, (3.8, 10.7), (3.65, 10.0))
arrow(ax, (8.8, 10.7), (8.85, 10.0))
arrow(ax, (3.65, 9.12), (3.65, 8.5), " HTTPS")
arrow(ax, (8.85, 9.12), (8.85, 8.5))
arrow(ax, (3.65, 7.57), (2.55, 6.92))
arrow(ax, (4.5, 6.25), (4.7, 6.25), "")
arrow(ax, (6.55, 5.72), (6.55, 5.15), " run job")
arrow(ax, (11.5, 6.4), (12.25, 8.2), "", rad=0.1)
arrow(ax, (11.5, 6.1), (12.25, 6.6))
arrow(ax, (11.5, 4.6), (12.25, 5.0), "")
ax.text(11.62, 4.35, "blinded\nprompts", fontsize=8.5, color="#44546A", style="italic")
arrow(ax, (11.5, 3.6), (12.25, 3.5), "")
ax.text(11.62, 3.15, "SSRF-safe", fontsize=8.5, color="#44546A", style="italic")
save(f, "architecture")

# ---------- pipeline to tests ----------
pm = stats.per_module()
name = {m[0]: m[1] for m in meta.MODULES}
W, H = 16, 7.6
f, ax = fig(W, H)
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
    box(
        ax, x, y, w, 1.55, m, f"{name[m]}\n\n{v['fr']} FR  |  {v['tests']} tests", head=True, fs=8.6
    )
    ax.text(
        x + w / 2,
        y + 0.18,
        f"{v['tc_pass']} of {v['fr']} FR passed",
        ha="center",
        fontsize=9,
        fontweight="bold",
        color="#1E6B34",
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
