import json
import os

GITLAB_API_URL = os.getenv("GITLAB_API_URL", "https://gitlab.com/api/v4").rstrip("/")
GITLAB_TOKEN = os.getenv("GITLAB_API_TOKEN")

GITLAB_PROJECT_IDS = [p.strip() for p in os.getenv("GITLAB_PROJECTS", "").split(",") if p.strip()]
GITLAB_GROUP_ID = os.getenv("GITLAB_GROUP", "").strip() or None

REVIEW_REMINDER_AFTER_HOURS = float(os.getenv("REMIND_AFTER_HOURS", "24"))

INCLUDE_DRAFT_MRS = os.getenv("INCLUDE_DRAFT_MRS", "false").lower() == "true"
COUNT_COMMENTS_AS_REVIEWED = os.getenv("COUNT_COMMENTS_AS_REVIEWED", "true").lower() == "true"
COUNT_THUMBSUP_AS_REVIEWED = os.getenv("COUNT_THUMBSUP_AS_REVIEWED", "false").lower() == "true"

SLACK_BOT_TOKEN = os.getenv("SLACK_API_TOKEN")

try:
    REVIEWER_EMAILS = json.loads(os.getenv("TEAM_EMAILS", "[]"))
except json.JSONDecodeError as exc:
    raise SystemExit(f"TEAM_EMAILS is not valid JSON: {exc}")

if not isinstance(REVIEWER_EMAILS, list):
    raise SystemExit('TEAM_EMAILS must be a JSON array of emails, e.g. ["person@company.com"]')

GITLAB_USERNAME_PREFIX = os.getenv("USERNAME_PREFIX", "")

LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
HTTP_TIMEOUT_SECONDS = float(os.getenv("HTTP_TIMEOUT_SECONDS", "15"))
MAX_RETRIES = int(os.getenv("MAX_RETRIES", "3"))


def validate() -> None:
    """Fail fast on missing required config instead of erroring deep in a run."""
    missing = []
    if not GITLAB_TOKEN:
        missing.append("GITLAB_API_TOKEN")
    if not SLACK_BOT_TOKEN:
        missing.append("SLACK_API_TOKEN")
    if not GITLAB_PROJECT_IDS and not GITLAB_GROUP_ID:
        missing.append("GITLAB_PROJECTS or GITLAB_GROUP")
    if missing:
        raise SystemExit(f"Missing required configuration: {', '.join(missing)}")
