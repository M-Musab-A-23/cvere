import json
import re
import xml.etree.ElementTree as ET

import config  # noqa: F401  (sets the paths)

R = str(config.ROOT) + "/"
srs = open(R + "docs/srs.md").read()
tr = open(R + "docs/traceability.md").read()


def cells(line):
    return [c.strip() for c in line.strip().strip("|").split(" | ")]


reqs = {}
for l in srs.split("\n"):
    m = re.match(r"\| (N?FR-\d+) \|", l)
    if not m:
        continue
    c = cells(l)
    rid = c[0]
    if rid.startswith("FR"):
        reqs[rid] = dict(
            id=rid,
            module=c[1],
            text=c[2],
            accept=c[3],
            status=(c[4] if len(c) > 4 else "Implemented"),
        )
    else:
        reqs[rid] = dict(
            id=rid, module="", text=c[1], accept=c[2] if len(c) > 2 else "", status="Implemented"
        )
# nfr category from srs headings
cat = None
for l in srs.split("\n"):
    if l.startswith("### 5."):
        cat = re.sub(r"^### 5\.\d+ ", "", l).strip()
    m = re.match(r"\| (NFR-\d+) \|", l)
    if m:
        reqs[m.group(1)]["category"] = cat
# junit
res = {}
for tc in ET.parse(str(config.JUNIT)).getroot().iter("testcase"):
    cls = tc.get("classname")
    name = re.sub(r"\[.*", "", tc.get("name"))
    f = cls.replace(".", "/")
    # classname like backend.tests.test_x or backend.tests.test_x.TestClass
    st = (
        "skipped"
        if tc.find("skipped") is not None
        else (
            "failed"
            if (tc.find("failure") is not None or tc.find("error") is not None)
            else "passed"
        )
    )
    parts = cls.split(".")
    for k in range(len(parts), 1, -1):
        path = "/".join(parts[:k]) + ".py"
        import os

        if os.path.exists(R + path):
            key = path + "::" + name
            break
    prev = res.get(key)
    if prev != "failed":
        res[key] = (
            st if prev in (None, "passed", "skipped") and st != "skipped" or prev is None else prev
        )
fe = json.load(open(str(config.VITEST)))
feres = {}
for r in fe["testResults"]:
    f = r["name"].split("/frontend/")[1]
    for a in r["assertionResults"]:
        feres.setdefault("frontend/" + f, []).append(
            (" ".join(a["ancestorTitles"] + [a["title"]]), a["status"])
        )
# traceability refs
for l in tr.split("\n"):
    m = re.match(r"\| (N?FR-\d+) \|", l)
    if not m:
        continue
    c = cells(l)
    rid = c[0]
    if rid not in reqs:
        continue
    refs = re.findall(r"`([^`]+)`(?::\s*([^<|]*))?", c[4]) if len(c) > 4 else []
    tests = []
    for path, desc in refs:
        if "::" in path:
            st = res.get(path)
            if st is None:
                base = path.split("::")[0] + "::" + path.split("::")[-1]
                st = res.get(base, "not run")
            tests.append(dict(ref=path, kind="py", status=st))
        elif path.startswith("frontend/") and ".test." in path:
            cands = feres.get(path, [])
            desc = (desc or "").strip()
            st = "not run"
            if cands:
                hits = [s for n, s in cands if desc and (desc in n or n in desc)]
                st = (
                    ("passed" if all(h == "passed" for h in hits) else "failed")
                    if hits
                    else ("passed" if all(s == "passed" for _, s in cands) else "failed")
                )
            tests.append(dict(ref=path + (": " + desc if desc else ""), kind="fe", status=st))
        elif path.startswith("frontend/e2e") or path.endswith(".spec.js"):
            tests.append(dict(ref=path, kind="e2e", status="CI"))
    reqs[rid]["tests"] = tests
    reqs[rid]["files"] = re.findall(r"`([^`]+)`", c[3]) if len(c) > 3 else []
    reqs[rid]["other"] = c[5] if len(c) > 5 else ""
json.dump(
    dict(
        reqs=reqs,
        py_total=len(res),
        py_status={s: sum(1 for v in res.values() if v == s) for s in set(res.values())},
    ),
    open(str(config.DATA), "w"),
    indent=1,
)
from collections import Counter

print(len(reqs))
print(Counter(t["status"] for r in reqs.values() for t in r.get("tests", [])))
print(
    [
        (r["id"], [t["ref"] for t in r["tests"] if t["status"] == "not run"])
        for r in reqs.values()
        if any(t["status"] == "not run" for t in r.get("tests", []))
    ][:10]
)
print([r["id"] for r in reqs.values() if not r.get("tests")])
# end to end specs
d = json.load(open(str(config.DATA)))
sec = tr.split("## End-to-end coverage")[1]
n = 0
for l in sec.split("\n"):
    m = re.match(r"\| `([^`]+\.spec\.js)` \| (.*) \|$", l)
    if not m:
        continue
    for rid in set(re.findall(r"N?FR-\d+", m.group(2))):
        if rid in d["reqs"]:
            d["reqs"][rid].setdefault("tests", []).append(
                dict(ref="frontend/e2e/" + m.group(1), kind="e2e", status="CI")
            )
            n += 1
json.dump(d, open(str(config.DATA), "w"), indent=1)
print("e2e links", n)
