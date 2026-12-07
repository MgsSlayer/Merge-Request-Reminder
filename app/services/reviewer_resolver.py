import logging

from slack_sdk.errors import SlackApiError

import config
from services.gitlab_client import GitlabApiError

logger = logging.getLogger(__name__)


class ReviewerResolver:
    """Resolves a GitLab reviewer to a Slack user id via email. REVIEWER_EMAILS is a
    list of known emails - for each one, the username it would produce under
    GITLAB_USERNAME_PREFIX (and with no prefix at all, as a fallback form) is
    compared against the reviewer's actual GitLab username, so no explicit
    username->email pairing has to be maintained by hand. Falls back to GitLab's
    own public-email profile field if no email in the list matches. Results are
    cached for the lifetime of one run."""

    def __init__(self, gitlab_client, slack_client):
        self.gitlab_client = gitlab_client
        self.slack_client = slack_client
        self._cache = {}

    def resolve(self, gitlab_username, gitlab_user_id):
        if gitlab_username in self._cache:
            return self._cache[gitlab_username]

        email = self._match_known_email(gitlab_username) or self._get_gitlab_public_email(gitlab_user_id)
        slack_user_id = self._lookup_by_email(email) if email else None

        self._cache[gitlab_username] = slack_user_id
        return slack_user_id

    @staticmethod
    def _match_known_email(gitlab_username):
        for email in config.REVIEWER_EMAILS:
            local_part = email.split("@", 1)[0]
            if gitlab_username in (f"{config.GITLAB_USERNAME_PREFIX}{local_part}", local_part):
                return email
        return None

    def _get_gitlab_public_email(self, gitlab_user_id):
        try:
            user = self.gitlab_client.get_user(gitlab_user_id)
        except GitlabApiError as exc:
            logger.warning("Could not fetch GitLab user %s for Slack resolution: %s", gitlab_user_id, exc)
            return None
        return user.get("public_email") or None

    def _lookup_by_email(self, email):
        try:
            response = self.slack_client.users_lookupByEmail(email=email)
            return response["user"]["id"]
        except SlackApiError as exc:
            logger.debug("Slack lookup by email failed for %s: %s", email, exc.response.get("error"))
            return None
