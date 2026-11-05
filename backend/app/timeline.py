"""Audit entries as sentences for the application timeline and the activity log."""

from .models import AuditLog

# Entries that are bookkeeping, not history: one per outside request of a verification run, and
# every autosave of a scorecard draft.
HIDDEN_ACTIONS = ("verification_request", "scorecard_draft_saved")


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
    if action == "interview_invited":
        return f"Invited to the {detail.get('stage')} interview{_by(entry)}"
    if action == "interview_invitation_message":
        return f"Invitation message copied again{_by(entry)}"
    if action == "interview_kit_requested":
        return f"Interview kit v{detail.get('version')} requested{_by(entry)}"
    if action == "interview_kit_generated":
        return f"Interview kit v{detail.get('version')} ready ({detail.get('source')})"
    if action == "interview_kit_failed":
        return f"Interview kit could not be made: {detail.get('error') or 'unknown error'}"
    if action == "interview_kit_edited":
        return f"Interview kit edited into v{detail.get('version')}{_by(entry)}"
    if action == "interview_booked":
        return f"{detail.get('stage')} interview booked for {detail.get('starts_at')}{_by(entry)}"
    if action == "interview_rescheduled":
        return (
            f"{detail.get('stage')} interview moved to {detail.get('starts_at')}"
            f"{_by(entry)}{_reason(entry)}"
        )
    if action == "interview_cancelled":
        return f"{detail.get('stage')} interview cancelled{_by(entry)}{_reason(entry)}"
    if action == "stage_changed":
        return f"Stage changed to {str(detail.get('to_stage', '')).replace('_', ' ')}"
    if action == "scorecard_started":
        return f"Scorecard started{_by(entry)}"
    if action == "scorecard_lint_warning":
        return f"Scorecard bias check asked for a revision{_by(entry)}"
    if action == "scorecard_submitted":
        warned = " despite a bias-check warning" if detail.get("submitted_despite_warnings") else ""
        return f"Scorecard submitted{warned}{_by(entry)}"
    if action == "scorecard_unlocked":
        return f"Scorecard unlocked{_by(entry)}{_reason(entry)}"
    if action == "candidate_exported_data":
        return "The candidate downloaded a copy of their data"
    if action == "candidate_deleted_application":
        if detail.get("outcome") == "withdrawn":
            return "The candidate withdrew and deleted their application"
        return "The candidate deleted their personal data"
    if action == "application_anonymised":
        why = {
            "retention": "the retention period ended",
            "candidate": "the candidate asked",
            "archived": "the hired candidate's application was archived",
        }.get(detail.get("reason"), "of the retention policy")
        return f"Personal data removed because {why}{_by(entry)}"
    return action.replace("_", " ").capitalize() + _by(entry)
