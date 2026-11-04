"""Audit entries as sentences for the application timeline and the activity log."""

from .models import AuditLog

# Entries that are bookkeeping, not history: one per outside request of a verification run.
HIDDEN_ACTIONS = ("verification_request",)


def _by(entry: AuditLog) -> str:
    return "" if entry.actor in ("system", "candidate") else f" by {entry.actor}"


def _reason(entry: AuditLog) -> str:
    reason = (entry.detail or {}).get("reason")
    return f": {reason}" if reason else ""


def _version(entry: AuditLog) -> str:
    version = (entry.detail or {}).get("rubric_version")
    return f"Rubric v{version}" if version else "The rubric"


def describe(entry: AuditLog) -> str:
    """A short sentence for one audit entry, naming the person if there is one."""
    action = entry.action
    detail = entry.detail or {}
    if action == "application_created":
        return "Application received from the candidate"
    if action == "cv_parsed":
        return "CV read and parsed"
    if action == "cv_parse_failed":
        return f"CV could not be read: {detail.get('error') or 'unknown error'}"
    if action == "cv_reparse_requested":
        return f"CV read again{_by(entry)}"
    if action == "verification_started":
        return f"Verification started{_by(entry)}"
    if action == "verification_skipped":
        return "Verification skipped because it is switched off"
    if action == "verification_completed":
        return "Verification finished"
    if action == "verification_failed":
        return f"Verification failed: {detail.get('error') or 'unknown error'}"
    if action == "assessment_started":
        again = " (re-assessment)" if detail.get("reassessment") else ""
        return f"{_version(entry)} used for assessment{again}{_by(entry)}"
    if action == "assessment_completed":
        fit = detail.get("fit_adjusted")
        score = f", fit {fit:g}" if isinstance(fit, int | float) else ""
        return f"Assessment finished against {_version(entry).lower()}{score}"
    if action == "assessment_failed":
        return f"Assessment failed: {detail.get('error') or 'unknown error'}"
    if action == "candidate_shortlisted":
        return f"Shortlisted{_by(entry)}{_reason(entry)}"
    if action == "candidate_rejected":
        return f"Rejected{_by(entry)}{_reason(entry)}"
    if action == "shortlist_undone":
        return f"Shortlist undone{_by(entry)}{_reason(entry)}"
    if action == "rejection_undone":
        return f"Rejection undone{_by(entry)}{_reason(entry)}"
    if action == "identity_revealed":
        return f"Identity shown{_by(entry)}"
    if action == "cv_viewed":
        return f"Original CV opened{_by(entry)}"
    if action == "note_added":
        return f"Note added{_by(entry)}"
    if action == "note_edited":
        return f"Note edited{_by(entry)}"
    if action == "note_deleted":
        return f"Note deleted{_by(entry)}"
    return action.replace("_", " ").capitalize() + _by(entry)
