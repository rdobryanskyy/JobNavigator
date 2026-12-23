"""The checks before a sending, and the Approval (SAD §6 Critical flow 1, Flow 10, Flow 12).

`check_package` gives all the reasons and saves nothing, also for Unattended Mode. `approve` takes
the first reason as its error, or queues the newest copy and commits the confirmations with it.
The codes are those of `approveApplication`. Logs have ids and codes only.
"""
import logging
from dataclasses import dataclass, field
from types import SimpleNamespace
from uuid import UUID

from sqlalchemy import or_

from backend.apply import answers, repo, repo_settings
from backend.apply.domain.companies import company_key, match_company
from backend.apply.domain.shapes import DOCUMENT_COLUMNS
from backend.apply.domain.timing import _utc, answer_expired
from backend.apply.snapshots import verify_snapshot
from backend.models.db import (
    Application, ApplicationPackage, CompanyConfirmation, Job, PackageSnapshot, RoleConfirmation,
    Submission, utcnow,
)
from backend.scraper._shared import still_open
from backend.scraper._shared.link_kinds import job_link

logger = logging.getLogger("jobnavigator.apply.approval")

# `needs_input` can get an Approval error that names what is missing
_CHECKED_STATUSES = ("ready", "needs_input")
# Also `approved`: the first application waits in the queue
_SENT_STATUSES = ("approved", "submitted", "unconfirmed")
_DOCUMENT_REFS = {"cv_pdf": "cv", "cover_letter_pdf": "cover_letter"}   # column -> ref_id


@dataclass(frozen=True)
class Reason:
    code: str
    details: dict = field(default_factory=dict)


class ApprovalError(Exception):
    def __init__(self, code: str, details: dict | None = None):
        super().__init__(code)
        self.code = code
        self.details = details or {}


@dataclass(frozen=True)
class _Findings:
    reasons: list
    snapshot_id: UUID | None
    confirmations: list   # new rows that the request confirms


# ── State and earlier applications ───────────────────────────────────────────

def _state_reason(db, package, has_gaps: bool) -> Reason | None:
    live_id = repo._live_submission_id(db, package.id)
    if live_id:
        return Reason("apply.submission_exists", {"submission_id": str(live_id)})
    if package.status == "ready" or (package.status in _CHECKED_STATUSES and has_gaps):
        return None
    return Reason("apply.invalid_state", {"status": package.status})


def already_applied(db, job_id, package_id=None) -> list:
    """An application for this vacancy, also for a posting that is merged with it.

    `package_id` is the package of the caller, which does not count.
    """
    job = db.query(Job).filter(Job.id == job_id).first() if job_id else None
    if job is None:
        return []
    root = job.duplicate_of or job.id
    ids = [row.id for row in db.query(Job.id).filter(
        or_(Job.id == root, Job.duplicate_of == root))]
    tracked = db.query(Application.id).filter(Application.job_id.in_(ids)).first()
    sent = db.query(ApplicationPackage.id).filter(
        ApplicationPackage.job_id.in_(ids), ApplicationPackage.id != package_id,
        ApplicationPackage.status.in_(_SENT_STATUSES)).first()
    return [Reason("apply.already_applied")] if tracked or sent else []


# ── Content ──────────────────────────────────────────────────────────────────

def _expired(db, item, now) -> bool:
    answer_id = item.get("verified_answer_id")
    row = repo_settings.get_answer(db, UUID(answer_id)) if answer_id else None
    return row is not None and answer_expired(row.kind, row.confirmed_at, now)


def _unanswered(item, snapshot) -> dict | None:
    """The open item of a mandatory question. The PDF of the copy answers an upload question."""
    column = DOCUMENT_COLUMNS.get(item["question_id"])
    if column is None:
        is_open = not (item.get("value") or "").strip()
        return {"kind": "answer_missing", "ref_id": item["question_id"]} if is_open else None
    # Without a copy, `apply.snapshot_outdated` tells what is necessary
    if snapshot is None or getattr(snapshot, column):
        return None
    return {"kind": "document_missing", "ref_id": _DOCUMENT_REFS[column]}


def _missing(db, package, snapshot, now) -> list:
    """The open items, and what became incomplete after the preparation."""
    found = [{"kind": item["kind"], "ref_id": item["ref_id"]}
             for item in package.open_items if item["kind"] != "fact_without_source"]
    named = {item["ref_id"] for item in found}
    for item in package.answers:
        if item["question_id"] in named:
            continue
        if _expired(db, item, now):
            found.append({"kind": "answer_expired", "ref_id": item["question_id"]})
        elif item.get("required"):
            missing = _unanswered(item, snapshot)
            if missing and missing not in found:
                found.append(missing)
    return found


def _content_reasons(db, package, snapshot, now) -> list:
    reasons = []
    missing = _missing(db, package, snapshot, now)
    if missing:
        reasons.append(Reason("apply.incomplete", {"open_items": missing}))
    unsourced = [{"fact_id": fact["fact_id"], "text": fact["text"]} for fact in package.facts
                 if not (fact.get("source") and fact.get("source_ref"))]
    if unsourced:
        reasons.append(Reason("apply.fact_without_source", {"facts": unsourced}))
    return reasons


def _uses_old_answer(db, snapshot) -> bool:
    """True if a Verified Answer of the copy is gone or changed. The rows do not change."""
    draft = SimpleNamespace(answers=snapshot.answers, facts=snapshot.facts, open_items=[],
                            status="approved")
    answers.ask_again_if_outdated(db, draft)
    return (draft.answers, draft.facts) != (snapshot.answers, snapshot.facts)


def _removed_answer(db, snapshot) -> bool:
    return db.query(Submission.id).filter(
        Submission.snapshot_id == snapshot.id, Submission.status == "cancelled",
        Submission.reason_code == "answer_removed").first() is not None


def _outdated(db, package, snapshot, seen_sha256) -> bool:
    """True if the Job Seeker must see a new copy. `seen_sha256` is None without an Approval."""
    if snapshot is None or seen_sha256 not in (None, snapshot.sha256):
        return True
    names = ("answers", "consents", "facts", "form_url")
    return (not verify_snapshot(snapshot)
            or any(getattr(package, name) != getattr(snapshot, name) for name in names)
            or _removed_answer(db, snapshot)
            or _uses_old_answer(db, snapshot))


def _employer_missing(db) -> list:
    settings = repo_settings.get_settings(db)
    if repo_settings.get_current_employer(db) or (
            settings and settings.no_current_employer_confirmed_at):
        return []
    return [Reason("apply.current_employer_missing")]


# ── Blocklist and the same role ──────────────────────────────────────────────

def _entry(row) -> dict:
    return {"id": str(row.id), "name": row.name}


def _blocklist(db, package, confirmed_ids) -> tuple[list, list]:
    """(reasons, new confirmations). No confirmation helps for an exact match."""
    exact, similar = [], []
    for entry in repo_settings.list_blocklist(db):
        match = match_company(entry.name, package.company)
        if match == "exact":
            exact.append(entry)
        elif match and not repo_settings.is_different_company_confirmed(
                db, entry.id, package.company):
            similar.append(entry)
    reasons = []
    if exact:
        reasons.append(Reason("apply.blocklist_match", {"entries": [_entry(e) for e in exact]}))
    # All unsaved entries, so that the next request can confirm all of them
    if any(entry.id not in confirmed_ids for entry in similar):
        reasons.append(Reason("apply.company_similar", {"entries": [_entry(e) for e in similar]}))
    rows = [CompanyConfirmation(blocklist_entry_id=entry.id,
                                company_key=company_key(package.company))
            for entry in similar if entry.id in confirmed_ids]
    return reasons, rows


def _previous(match) -> dict:
    return {"package_id": str(match.package_id) if match.package_id else None,
            "application_id": str(match.application_id) if match.application_id else None,
            "title": match.title,
            "submitted_at": match.submitted_at and _utc(match.submitted_at).isoformat()}


def _same_role(db, package, confirmed, now) -> tuple[list, list]:
    """(reasons, new confirmations) of the earlier applications without a saved confirmation."""
    saved = db.query(RoleConfirmation).filter(RoleConfirmation.package_id == package.id).all()
    saved_packages = {row.previous_package_id for row in saved} - {None}
    saved_rows = {row.previous_application_id for row in saved} - {None}
    open_matches = [m for m in repo.find_same_role(db, package.id, now=now)
                    if m.package_id not in saved_packages and m.application_id not in saved_rows]
    package_ids = {item.get("package_id") for item in confirmed} - {None}
    row_ids = {item.get("application_id") for item in confirmed} - {None}
    rows, unconfirmed = [], False
    for match in open_matches:
        if match.package_id in package_ids:
            rows.append(RoleConfirmation(
                package_id=package.id, previous_package_id=match.package_id))
        elif match.application_id in row_ids:
            rows.append(RoleConfirmation(
                package_id=package.id, previous_application_id=match.application_id))
        else:
            unconfirmed = True
    previous = {"previous": [_previous(match) for match in open_matches]}
    return ([Reason("apply.role_similar", previous)] if unconfirmed else []), rows


# ── All checks ───────────────────────────────────────────────────────────────

async def _vacancy_closed(db, package_id, check_link) -> list:
    """Ask the site. This comes first, so that the other checks read the rows after the wait.

    The page on a job board can close earlier or later than the Employer Form (AC-37).
    """
    package = repo._require(db, ApplicationPackage, package_id)
    job = db.query(Job).filter(Job.id == package.job_id).first() if package.job_id else None
    url = package.form_url or (job_link(job) if job else None)
    db.commit()   # no open transaction during the request
    state, _reason = await (check_link or still_open.check_link)(url)
    return [Reason("apply.vacancy_closed")] if state == still_open.CLOSED else []


def _findings(db, package_id, closed, now, *, seen_sha256=None, company_ids=(),
              roles=()) -> _Findings:
    """The reasons in the order of their importance."""
    package = repo._require(db, ApplicationPackage, package_id)
    snapshot = (db.query(PackageSnapshot).filter(PackageSnapshot.package_id == package_id)
                .order_by(PackageSnapshot.version.desc()).populate_existing().first())
    content = _content_reasons(db, package, snapshot, now)
    state = _state_reason(db, package, bool(content))
    outdated = _outdated(db, package, snapshot, seen_sha256)
    blocked, company_rows = _blocklist(db, package, set(company_ids))
    similar_role, role_rows = _same_role(db, package, roles, now)
    reasons = [
        *([state] if state else []), *already_applied(db, package.job_id, package.id), *content,
        *([Reason("apply.snapshot_outdated")] if outdated else []),
        *_employer_missing(db), *closed, *blocked, *similar_role]
    return _Findings(reasons, snapshot.id if snapshot else None, [*company_rows, *role_rows])


async def check_package(db, package_id, *, now=None, check_link=None) -> list[Reason]:
    """All that stops the sending of this package. [] means nothing."""
    closed = await _vacancy_closed(db, package_id, check_link)
    return _findings(db, package_id, closed, now or utcnow()).reasons


def _queue(db, package_id, found: _Findings, now) -> Submission:
    try:
        return repo.enqueue_submission(
            db, package_id, found.snapshot_id, mode="approval", rows=found.confirmations, now=now)
    except repo.SubmissionExists as error:
        raise ApprovalError("apply.submission_exists",
                            {"submission_id": str(error.submission_id)}) from None
    except (repo.InvalidState, repo.NotFound):   # the package or its copy changed after the checks
        package = repo.get_package(db, package_id)
        if package is None:
            raise
        if package.status == "ready":
            raise ApprovalError("apply.snapshot_outdated") from None
        raise ApprovalError("apply.invalid_state", {"status": package.status}) from None


async def approve(db, package_id, *, snapshot_sha256, different_company_entry_ids=(),
                  different_role_from=(), now=None, check_link=None) -> Submission:
    """The Approval of the copy that the Job Seeker saw. ApprovalError: nothing is saved."""
    now = now or utcnow()
    closed = await _vacancy_closed(db, package_id, check_link)
    try:
        # A second Approval, or a change of an answer or of the Blocklist, waits for the commit
        repo_settings._lock_account(db)
        found = _findings(db, package_id, closed, now, seen_sha256=snapshot_sha256,
                          company_ids=different_company_entry_ids, roles=different_role_from)
        if found.reasons:
            first = found.reasons[0]
            raise ApprovalError(first.code, first.details)
        return _queue(db, package_id, found, now)
    except Exception as error:
        db.rollback()
        if isinstance(error, ApprovalError):
            logger.info("package %s: no Approval, %s", package_id, error.code)
        raise
