import json

import config  # noqa: F401  (sets the paths)
import meta

D = json.load(open(str(config.DATA)))["reqs"]


def mod_of(r):
    m = r["module"].split(",")[0].strip()
    return m


FR = [r for k, r in D.items() if k.startswith("FR")]
NFR = [r for k, r in D.items() if k.startswith("NFR")]


def per_module():
    out = {}
    for mid, *_ in meta.MODULES:
        frs = [r for r in FR if mod_of(r) == mid]
        refs = {t["ref"] for r in frs for t in r.get("tests", [])}
        [t["status"] for r in frs for t in r.get("tests", [])]
        impl = [r for r in frs if r["status"].lower().startswith("impl")]
        part = [r for r in frs if r["status"].lower().startswith("partial")]
        tcs = len(frs)
        tc_pass = sum(
            1
            for r in frs
            if r.get("tests") and all(t["status"] in ("passed", "CI") for t in r["tests"])
        )
        out[mid] = dict(
            fr=len(frs),
            impl=len(impl),
            partial=len(part),
            planned=len(frs) - len(impl) - len(part),
            tests=len(refs),
            tc=tcs,
            tc_pass=tc_pass,
            ids=[r["id"] for r in frs],
        )
    return out


if __name__ == "__main__":
    for k, v in per_module().items():
        print(k, {a: b for a, b in v.items() if a != "ids"})
    print(sum(v["fr"] for v in per_module().values()), len(FR), len(NFR))


def totals():
    """Functional requirement counts by status: implemented, partial, planned."""
    pm = per_module().values()
    return {k: sum(v[k] for v in pm) for k in ("fr", "impl", "partial", "planned")}


def nfr_by_module():
    """NFR ids per module, from the module table of docs/traceability.md."""
    import re

    tr = open(str(config.ROOT / "docs" / "traceability.md")).read()
    sec = tr.split("## 2. Requirements by module")[1].split("## 3.")[0]
    out = {}
    for line in sec.split("\n"):
        m = re.match(r"\| (M\d+|Platform) \| (.*) \|$", line)
        if m:
            out[m.group(1)] = re.findall(r"NFR-\d+", m.group(2))
    return out


def v1_by_module():
    """FR count per module in SRS version 1.0 (FR-01 to FR-75)."""
    return {
        mid: sum(1 for r in FR if mod_of(r) == mid and int(r["id"][3:]) <= 75)
        for mid, *_ in meta.MODULES
    }
