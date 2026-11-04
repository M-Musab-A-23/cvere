"""Combine what the CV says about itself with what verifiers found.

The CV-only verdict (`cv_internal`) is the starting point. Verifier results are first reduced to
one "best" result per claim, then compared with the internal verdict using the table below.

Reducing several results to one (a contradiction is never hidden by a support):

    any contradicted  ->  the contradicted result with the highest confidence
    else any supported  ->  the supported result with the highest confidence
    else any partly_supported  ->  the partly supported result with the highest confidence
    else  ->  the unverifiable result with the highest confidence

Merge table. Rows are the best verifier result, columns the internal verdict. "=" means the
internal verdict stays; the reason and confidence of the winner are used otherwise.

    verifier result   internal:  supported         partly_supported  unverifiable      contradicted
    ----------------  ---------  ----------------  ----------------  ----------------  ------------
    contradicted                 contradicted      contradicted      contradicted      contradicted
    supported                    supported (ext.)  supported (ext.)  supported (ext.)  supported
    partly_supported             = (supported)     partly_supported  partly_supported  =
    unverifiable                 =                 =                 =                 =

So an external check that supports a claim beats the CV; one that contradicts it beats everything;
and one that could not check anything never lowers an internal "supported" or "partly_supported".

A result may also carry flags (for instance "ownership_check" from `github_repo`). Flags do not
take part in the table: they are kept in `verifications` and the assessment turns them into
recruiter flags, apart from the "contradicted_claim" flag.

Every source stays on record: `verified_by` lists "cv_internal" and each verifier that ran, and
`verifications` keeps each verifier's full result.
"""

from agents.assessment.corroborate import Corroboration

from .base import VerificationResult

_RANK = {"contradicted": 3, "supported": 2, "partly_supported": 1, "unverifiable": 0}


def best_result(results: list[VerificationResult]) -> VerificationResult:
    return max(results, key=lambda r: (_RANK[r.verdict], r.confidence))


def _wins(external: str, internal: str) -> bool:
    if external == "contradicted":
        return True
    if external == "supported":
        return True
    if external == "partly_supported":
        return internal in ("partly_supported", "unverifiable")
    return False


def merge(internal: Corroboration, results: list[VerificationResult]) -> Corroboration:
    """The claim's verdict after verification. Returns `internal` unchanged when nothing ran."""
    if not results:
        return internal
    best = best_result(results)
    notes = list(internal.notes)
    for result in results:
        notes.extend(n for n in result.notes if n not in notes)
    sources = list(dict.fromkeys([*internal.verified_by, *(r.verifier for r in results)]))
    verifications = [r.to_dict() for r in results]

    if _wins(best.verdict, internal.verdict):
        if best.verdict != internal.verdict:
            notes.append(f"Previously {internal.verdict} from the CV alone")
        return Corroboration(
            verdict=best.verdict,
            confidence=best.confidence,
            reason=best.reason,
            notes=notes,
            verified_by=sources,
            verifications=verifications,
            externally_supported=best.verdict == "supported" and best.needs_network,
        )

    if best.verdict == "partly_supported":
        notes.append(f"{best.verifier}: {best.reason}")
    return Corroboration(
        verdict=internal.verdict,
        confidence=internal.confidence,
        reason=internal.reason,
        notes=notes,
        verified_by=sources,
        verifications=verifications,
        externally_supported=False,
    )
