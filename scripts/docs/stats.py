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
        tcs = len(frs)
        tc_pass = sum(
            1
            for r in frs
            if r.get("tests") and all(t["status"] in ("passed", "CI") for t in r["tests"])
        )
        out[mid] = dict(
            fr=len(frs),
            impl=len(impl),
            planned=len(frs) - len(impl),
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
