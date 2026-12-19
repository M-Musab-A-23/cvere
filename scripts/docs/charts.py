import config  # noqa: F401  (sets the paths)
import matplotlib

matplotlib.use("Agg")
import collections
import json

import matplotlib.pyplot as plt
import meta
import stats
import tc

plt.rcParams["font.family"] = "Liberation Serif"
plt.rcParams["font.size"] = 12
# drawn at the printed size (full text width, half a page high), so the text prints at 12 pt
W, H = 6.46, 4.25
N = "#1F3864"
L = "#8FAADC"
P = "#C9D6E8"
OUT = config.DIAG
pm = stats.per_module()
mods = [m[0] for m in meta.MODULES]


def lab(m):
    return {"Platform": "Queue", "Orchestration": "Orch.\n(planned)"}.get(m, m)


# 1 FR per module
f, ax = plt.subplots(figsize=(W, H))
impl = [pm[m]["impl"] for m in mods]
part = [pm[m]["partial"] for m in mods]
plan = [pm[m]["planned"] for m in mods]
x = [lab(m) for m in mods]
ax.bar(x, impl, color=N, label="Implemented")
ax.bar(
    x,
    part,
    bottom=impl,
    color=L,
    edgecolor=N,
    label="Partial: rule-based baseline, LLM version planned",
)
ax.bar(
    x,
    plan,
    bottom=[a + b for a, b in zip(impl, part, strict=True)],
    color=P,
    edgecolor=N,
    hatch="//",
    label="Planned (FYDP-II)",
)
for i, _ in enumerate(mods):
    ax.text(
        i,
        impl[i] + part[i] + plan[i] + 0.2,
        str(impl[i] + part[i] + plan[i]),
        ha="center",
        fontsize=12,
    )
ax.set_ylabel("Functional requirements")
ax.set_ylim(0, 17)
ax.legend(frameon=False, loc="upper left", fontsize=12, bbox_to_anchor=(0, -0.12), ncol=1)
ax.spines[["top", "right"]].set_visible(False)
ax.set_title(
    f"Functional requirements per module\n({sum(impl) + sum(part) + sum(plan)} in total: "
    f"{sum(impl)} implemented, {sum(part)} partial, {sum(plan)} planned)",
    fontsize=12,
    color=N,
)
f.tight_layout()
f.savefig(OUT + "chart_fr_per_module.png", dpi=200)
plt.close(f)
# 2 test cases per module
g = collections.defaultdict(collections.Counter)
for t in tc.TCS:
    g[t["group"]][t["result"]] += 1
f, ax = plt.subplots(figsize=(W, H))
p = [sum(v for k, v in g[m].items() if k.startswith("Pass")) for m in mods]
pl = [g[m]["Planned"] for m in mods]
ax.bar([lab(m) for m in mods], p, color=N, label="Executed and passed")
ax.bar(
    [lab(m) for m in mods],
    pl,
    bottom=p,
    color=P,
    edgecolor=N,
    hatch="//",
    label="Planned, not yet run",
)
for i in range(len(mods)):
    ax.text(i, p[i] + pl[i] + 0.6, str(p[i] + pl[i]), ha="center", fontsize=12)
ax.set_ylabel("Test cases")
ax.set_ylim(0, 52)
ax.legend(frameon=False, loc="upper left")
ax.spines[["top", "right"]].set_visible(False)
ax.set_title("Functional test cases per module (planned and executed)", fontsize=12, color=N)
f.tight_layout()
f.savefig(OUT + "chart_tc_per_module.png", dpi=200)
plt.close(f)
# 3 NFR test cases per category
cats = list(tc.NCODE)
f, ax = plt.subplots(figsize=(W, H))
D = json.load(open(str(config.DATA)))["reqs"]
nreq = [
    sum(1 for k, r in D.items() if k.startswith("NFR") and r.get("category") == c) for c in cats
]
ntc = [sum(g[c].values()) for c in cats]
names = [c.replace("Accessibility and usability", "Accessibility") for c in cats][::-1]
nreq, ntc = nreq[::-1], ntc[::-1]
y = range(len(cats))
w = 0.38
ax.barh([i + w / 2 for i in y], nreq, w, color=L, label="Requirements")
ax.barh([i - w / 2 for i in y], ntc, w, color=N, label="Test cases (all passed)")
for i in y:
    ax.text(nreq[i] + 0.12, i + w / 2, str(nreq[i]), va="center", fontsize=12)
    ax.text(ntc[i] + 0.12, i - w / 2, str(ntc[i]), va="center", fontsize=12)
ax.set_yticks(list(y))
ax.set_yticklabels(names, fontsize=12)
ax.legend(frameon=False, loc="lower right")
ax.spines[["top", "right"]].set_visible(False)
ax.set_xlim(0, 12)
ax.set_title("Non-functional requirements and test cases", fontsize=12, color=N)
f.tight_layout()
f.savefig(OUT + "chart_nfr.png", dpi=200)
plt.close(f)
# 4 automated tests by level
levels = [
    ("Unit (backend, agents)", 781 + 173),
    ("API and integration", 493),
    ("Security", 295),
    ("Static isolation", 118),
    ("Migrations", 7),
    ("Evaluation harness", 222),
    ("Frontend components", 1006),
]
f, ax = plt.subplots(figsize=(W, H))
ax.barh([l for l, _ in levels][::-1], [n for _, n in levels][::-1], color=N)
for i, (l, n) in enumerate(levels[::-1]):
    ax.text(n + 12, i, f"{n:,}", va="center", fontsize=12)
ax.set_xlim(0, 1200)
ax.spines[["top", "right"]].set_visible(False)
ax.set_xlabel("Executed automated tests (all passed, 4 skipped)")
ax.set_title("Automated tests by level: 3,091 executed (17 Dec 2026)", fontsize=12, color=N)
f.tight_layout()
f.savefig(OUT + "chart_tests_by_level.png", dpi=200)
plt.close(f)
print("charts ok", sum(p), sum(pl), sum(ntc))
