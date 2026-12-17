import collections
import json
import re

import config  # noqa: F401  (sets the paths)
import meta

D = json.load(open(str(config.DATA)))["reqs"]
API = {
    "test_api.py",
    "test_portal.py",
    "test_parsing_api.py",
    "test_m3_downstream.py",
    "test_assessment_api.py",
    "test_verification_api.py",
    "test_ranking_api.py",
    "test_shortlist.py",
    "test_compare.py",
    "test_interview_plan.py",
    "test_interview_kits_api.py",
    "test_scheduling.py",
    "test_scorecards.py",
    "test_decisions.py",
    "test_offers.py",
    "test_candidate_feedback.py",
    "test_review_requests.py",
    "test_demographics.py",
    "test_fairness_api.py",
    "test_workspace_api.py",
    "test_candidate_page.py",
    "test_notes.py",
    "test_activity.py",
    "test_actors.py",
    "test_access.py",
    "test_users.py",
    "test_auth.py",
    "test_queue.py",
    "test_queue_api.py",
    "test_cli.py",
    "test_data_rights.py",
    "test_retention.py",
    "test_retention_api.py",
    "test_rubric_hybrid.py",
}
SEC = {
    "test_route_protection.py",
    "test_cors.py",
    "test_error_responses.py",
    "test_security_headers.py",
    "test_sensitive_data.py",
    "test_upload_security.py",
    "test_startup_checks.py",
}
EVAL = {
    "test_eval_harness.py",
    "test_eval_m6.py",
    "test_eval_m9_blinding.py",
    "test_eval_m9_institution.py",
    "test_eval_hard_set.py",
    "test_eval_m3_consented.py",
    "test_parse_eval.py",
    "test_run_m3_report.py",
    "test_baselines.py",
}


def level(t):
    if t["kind"] == "fe":
        return "UI"
    if t["kind"] == "e2e":
        return "E2E"
    f = t["ref"].split("::")[0].split("/")[-1]
    if f in API:
        return "API"
    if f in SEC:
        return "Security"
    if f in EVAL:
        return "Evaluation"
    if f == "test_fairness_isolation.py":
        return "Static"
    if f == "test_migrations.py":
        return "Migration"
    return "Unit"


NCODE = {
    "Privacy": "PRV",
    "Security": "SEC",
    "Performance": "PRF",
    "Reliability": "REL",
    "Fairness": "FAI",
    "Explainability": "EXP",
    "Maintainability": "MNT",
    "Accessibility and usability": "USA",
}
UC_OF = {f: u[0] for u in meta.UC for f in u[4]}
UCN_OF = collections.defaultdict(list)
for u in meta.UC:
    for n in u[5]:
        UCN_OF[n].append(u[0])


def clauses(text):
    raw = re.split(r"; (?![^()]*\))", text)
    parts = []
    buf = ""
    for c in raw:
        buf = c if not buf else buf + "; " + c
        if (buf.count('"') + buf.count("\u201c")) % 2 == 0:
            parts.append(buf.strip().rstrip("."))
            buf = ""
    if buf:
        parts.append(buf.strip().rstrip("."))
    parts = [p for p in parts if p]
    return [p[0].upper() + p[1:] for p in parts]


def mod_of(r):
    return r["module"].split(",")[0].strip()


def result(r):
    if r["status"].lower().startswith("plan"):
        return "Planned"
    ts = r.get("tests", [])
    if not ts:
        return (
            "Pass (inspection)"
            if r.get("other", "").lower().startswith(("inspection", "demonstration"))
            else "Pass (evaluation)"
        )
    if any(t["status"] == "failed" for t in ts):
        return "Fail"
    if r["status"].lower().startswith("partial"):
        return "Pass (baseline)"
    return "Pass"


def build():
    tcs = []
    for mid, *_ in meta.MODULES:
        n = 0
        for k in sorted(
            [k for k in D if k.startswith("FR") and mod_of(D[k]) == mid], key=lambda x: int(x[3:])
        ):
            r = D[k]
            lv = sorted(
                {level(t) for t in r.get("tests", [])},
                key=[
                    "Unit",
                    "API",
                    "Security",
                    "Static",
                    "Evaluation",
                    "Migration",
                    "UI",
                    "E2E",
                ].index,
            ) or ["Planned"]
            for c in clauses(r["accept"]):
                n += 1
                tcs.append(
                    dict(
                        id=f"TC-{mid if mid not in ('Platform', 'Orchestration') else ('PLT' if mid == 'Platform' else 'ORC')}-{n:02d}",
                        group=mid,
                        req=k,
                        uc=UC_OF.get(k, ""),
                        cond=c,
                        level=", ".join(lv),
                        result=result(r),
                        title=meta.TITLE[k],
                    )
                )
    for cat, code in NCODE.items():
        n = 0
        for k in sorted(
            [k for k in D if k.startswith("NFR") and D[k].get("category") == cat],
            key=lambda x: int(x[4:]),
        ):
            r = D[k]
            lv = sorted(
                {level(t) for t in r.get("tests", [])},
                key=[
                    "Unit",
                    "API",
                    "Security",
                    "Static",
                    "Evaluation",
                    "Migration",
                    "UI",
                    "E2E",
                ].index,
            ) or [
                "Inspection"
                if r.get("other", "").lower().startswith("inspection")
                else (
                    "Demonstration"
                    if r.get("other", "").lower().startswith("demonstration")
                    else "Evaluation"
                )
            ]
            for c in clauses(r["accept"]):
                n += 1
                tcs.append(
                    dict(
                        id=f"TC-{code}-{n:02d}",
                        group=cat,
                        req=k,
                        uc=", ".join(UCN_OF.get(k, [])) or "System wide",
                        cond=c,
                        level=", ".join(lv),
                        result=result(r),
                        title=meta.NTITLE[k],
                    )
                )
    return tcs


TCS = build()
if __name__ == "__main__":
    c = collections.Counter(t["group"] for t in TCS)
    print(c, len(TCS))
    print(collections.Counter(t["result"] for t in TCS))
    print(TCS[0])
    print([t for t in TCS if t["req"] == "NFR-01"])
