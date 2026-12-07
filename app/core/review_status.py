import re
from datetime import datetime

import config

_REVIEW_REQUEST_RE = re.compile(r"requested review from (.+)", re.IGNORECASE)


def is_reviewable(mr):
    """Whether this MR should be considered at all."""
    if mr.get("draft") and not config.INCLUDE_DRAFT_MRS:
        return False
    return True


def get_pending_reviewers(mr, approvals, notes, award_emoji=None):
    """Given raw GitLab API data for one MR, return the reviewer dicts (id/username/name)
    who have not yet approved, (if enabled) commented, or (if enabled) reacted with a
    thumbsup emoji on the merge request."""
    reviewers = mr.get("reviewers") or []
    if not reviewers:
        return []

    reviewer_ids = {r["id"] for r in reviewers}
    done_ids = {entry["user"]["id"] for entry in approvals.get("approved_by", [])}

    if config.COUNT_COMMENTS_AS_REVIEWED:
        for note in notes:
            if note.get("system"):
                continue
            author_id = (note.get("author") or {}).get("id")
            if author_id in reviewer_ids:
                done_ids.add(author_id)

    if config.COUNT_THUMBSUP_AS_REVIEWED:
        for award in award_emoji or []:
            if award.get("name") != "thumbsup":
                continue
            author_id = (award.get("user") or {}).get("id")
            if author_id in reviewer_ids:
                done_ids.add(author_id)

    return [r for r in reviewers if r["id"] not in done_ids]


def get_reviewer_pending_since(mr, notes, reviewer_username):
    """Best-effort: GitLab has no API field for "when was this reviewer requested",
    so this looks for the most recent "requested review from @user" system note and
    uses its timestamp. GitLab doesn't document that note's exact wording, so the
    match is tolerant (looks for the reviewer's @username inside any review-request
    note) rather than an exact string. Falls back to the MR's creation time if no
    matching note is found, so a reviewer is never silently skipped."""
    latest = None
    for note in notes:
        if not note.get("system"):
            continue
        match = _REVIEW_REQUEST_RE.search(note.get("body", ""))
        if not match or f"@{reviewer_username}" not in match.group(1):
            continue
        created_at = note.get("created_at")
        if created_at and (latest is None or created_at > latest):
            latest = created_at

    timestamp = latest or mr["created_at"]
    return datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
