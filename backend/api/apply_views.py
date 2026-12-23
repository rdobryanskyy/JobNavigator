"""`ApplicationSummary` and `ApplicationDetail` of openapi.yaml, as JSON values."""
from backend.api.apply_common import _iso
from backend.api.apply_guard import is_unlocked
from backend.apply.domain.shapes import Question
from backend.apply.domain.timing import APPROVAL_LIFETIME
from backend.models.db import PackageSnapshot, Submission

# These reasons show the Blocklist, thus they need the PIN
_PRIVATE_REASONS = ("blocklist_match", "company_similar")


def summary(package) -> dict:
    return {
        "id": str(package.id), "job_id": str(package.job_id) if package.job_id else None,
        "company": package.company, "title": package.title, "origin": package.origin,
        "status": package.status, "reason_code": package.reason_code, "ats": package.ats,
        "submitted_at": _iso(package.submitted_at), "submitted_via": package.submitted_via,
        "copies_purged_at": _iso(package.copies_purged_at),
        "created_at": _iso(package.created_at), "updated_at": _iso(package.updated_at)}


def without_private_reasons(items: list, request, db) -> list:
    """The summaries. Without the PIN, a reason that shows the Blocklist is `hidden`."""
    private = [item["reason_code"] in _PRIVATE_REASONS for item in items]
    if not any(private) or is_unlocked(request, db):
        return items
    return [{**item, "reason_code": "hidden"} if hide else item
            for item, hide in zip(items, private)]


def _newest_snapshot(db, *criteria) -> dict | None:
    """The newest copy that agrees with `criteria`, without its PDF files."""
    copy = PackageSnapshot
    row = (db.query(copy.id, copy.version, copy.sha256,
                    copy.cover_letter_pdf.isnot(None).label("has_letter"), copy.created_at)
           .filter(*criteria).order_by(copy.version.desc()).first())
    if row is None:
        return None
    return {"id": str(row.id), "version": row.version, "sha256": row.sha256,
            "has_cover_letter": bool(row.has_letter), "created_at": _iso(row.created_at)}


def _submission(row, package) -> dict:
    expires = row.approved_at + APPROVAL_LIFETIME if row.approved_at else None
    times = ("approved_at", "created_at", "started_at", "clicked_at", "finished_at",
             "resolved_at", "marked_error_at")
    return {
        "id": str(row.id), "package_id": str(package.id), "company": package.company,
        "title": package.title, "mode": row.mode, "status": row.status, "attempt": row.attempt,
        "reason_code": row.reason_code, "approval_expires_at": _iso(expires),
        **{name: _iso(getattr(row, name)) for name in times}}


def _questions(answers) -> list:
    """`Question` of openapi.yaml, without the other keys of the stored answer."""
    return [{name: item.get(name) for name in Question.__annotations__} for item in answers]


def detail(db, package) -> dict:
    submissions = (db.query(Submission).filter(Submission.package_id == package.id)
                   .order_by(Submission.created_at.desc(), Submission.id).all())
    ids = ("company_id", "resume_id", "cover_letter_id", "application_id")
    return {
        **summary(package),
        **{name: str(value) if (value := getattr(package, name)) else None for name in ids},
        "reason_detail": package.reason_detail, "form_url": package.form_url,
        "form_source": package.form_source, "form_read_status": package.form_read_status,
        "questions": _questions(package.answers),
        "consents": package.consents, "facts": package.facts, "open_items": package.open_items,
        "current_snapshot": _newest_snapshot(db, PackageSnapshot.package_id == package.id),
        "submissions": [_submission(row, package) for row in submissions]}
