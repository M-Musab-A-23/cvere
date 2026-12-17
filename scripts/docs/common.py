import collections
import json

import config  # noqa: F401  (sets the paths)
import meta
import tc

D = json.load(open(str(config.DATA)))["reqs"]
DATE = "17 December 2026"
COVER = [
    ("PROJECT", "CVere: Final Year Design Project"),
    ("GROUP MEMBERS", "Muhammad Musab Abdullah\nAbdul Manan\nAbdul Rehman"),
    ("ADVISOR", "Dr. Syed Imran Ali"),
    ("CO-ADVISOR", "Prof. Maajid Maqbool"),
    ("CLASS", "BESE 14-A"),
]
TC_OF = collections.defaultdict(list)
for t in tc.TCS:
    TC_OF[t["req"]].append(t["id"])


def tc_range(rid):
    ids = TC_OF[rid]
    if not ids:
        return "-"
    return ids[0] if len(ids) == 1 else f"{ids[0]} to {ids[-1].split('-')[-1]}"


UC_OF = tc.UC_OF
STK = meta.STAKE


def src(keys):
    return ", ".join(STK[k] for k in keys.split())


PRI = {"M": "Must", "S": "Should", "C": "Could"}


def fr_ids(mod):
    return sorted(
        [k for k in D if k.startswith("FR") and D[k]["module"].split(",")[0].strip() == mod],
        key=lambda x: int(x[3:]),
    )


def nfr_ids(cat):
    return sorted(
        [k for k in D if k.startswith("NFR") and D[k].get("category") == cat],
        key=lambda x: int(x[4:]),
    )


CATS = list(tc.NCODE)
MODNAME = {m[0]: m[1] for m in meta.MODULES}


def strip_md(s):
    import re

    return re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
