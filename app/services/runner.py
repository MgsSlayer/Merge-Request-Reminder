import logging
from datetime import datetime, timezone

import config
from core.review_status import get_pending_reviewers, get_reviewer_pending_since, is_reviewable
from notifiers.base import ReminderContext
from services.gitlab_client import GitlabApiError

logger = logging.getLogger(__name__)


def resolve_project_ids(gitlab_client):
    project_ids = list(config.GITLAB_PROJECT_IDS)
    if config.GITLAB_GROUP_ID:
        try:
            group_projects = gitlab_client.list_group_projects(config.GITLAB_GROUP_ID)
            project_ids.extend(str(p["id"]) for p in group_projects)
        except GitlabApiError as exc:
            logger.error("Failed to expand group %s into projects: %s", config.GITLAB_GROUP_ID, exc)

    seen = set()
    deduped = []
    for pid in project_ids:
        if pid not in seen:
            seen.add(pid)
            deduped.append(pid)
    return deduped


def run_once(gitlab_client, notifiers):
    """One pass: check every configured project's open MRs and remind whoever is
    currently over threshold. No persisted state - each run is independent, so
    duplicate-reminder protection comes entirely from how often this is scheduled."""
    now = datetime.now(timezone.utc)
    project_ids = resolve_project_ids(gitlab_client)
    logger.info("Polling %d project(s)", len(project_ids))

    for project_id in project_ids:
        try:
            _process_project(gitlab_client, notifiers, project_id, now)
        except GitlabApiError as exc:
            logger.error("Skipping project %s due to GitLab API error: %s", project_id, exc)
        except Exception:
            logger.exception("Unexpected error processing project %s", project_id)


def _process_project(gitlab_client, notifiers, project_id, now):
    project = gitlab_client.get_project(project_id)
    project_name = project.get("name_with_namespace") or project.get("name") or str(project_id)

    merge_requests = gitlab_client.list_open_merge_requests(project_id)

    for mr in merge_requests:
        try:
            _process_merge_request(gitlab_client, notifiers, project_id, project_name, mr, now)
        except GitlabApiError as exc:
            logger.error(
                "Skipping MR !%s in project %s due to GitLab API error: %s", mr.get("iid"), project_id, exc
            )
        except Exception:
            logger.exception("Unexpected error processing MR !%s in project %s", mr.get("iid"), project_id)


def _process_merge_request(gitlab_client, notifiers, project_id, project_name, mr, now):
    if not is_reviewable(mr):
        return

    mr_iid = mr["iid"]
    approvals = gitlab_client.get_mr_approvals(project_id, mr_iid)
    notes = gitlab_client.list_mr_notes(project_id, mr_iid)
    award_emoji = (
        gitlab_client.list_mr_award_emoji(project_id, mr_iid)
        if config.COUNT_THUMBSUP_AS_REVIEWED
        else None
    )

    for reviewer in get_pending_reviewers(mr, approvals, notes, award_emoji):
        pending_since = get_reviewer_pending_since(mr, notes, reviewer["username"])
        pending_hours = (now - pending_since).total_seconds() / 3600

        if pending_hours < config.REVIEW_REMINDER_AFTER_HOURS:
            continue

        ctx = ReminderContext(
            reviewer_id=reviewer["id"],
            reviewer_username=reviewer["username"],
            reviewer_name=reviewer.get("name", reviewer["username"]),
            mr_title=mr["title"],
            mr_url=mr["web_url"],
            project_name=project_name,
            pending_since=pending_since,
            pending_hours=pending_hours,
        )

        for notifier in notifiers:
            notifier.send(ctx)
