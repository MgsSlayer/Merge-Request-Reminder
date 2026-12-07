import logging

from slack_sdk.errors import SlackApiError

from notifiers.base import Notifier

logger = logging.getLogger(__name__)


def _format_duration(hours):
    total_minutes = int(hours * 60)
    days, rem_minutes = divmod(total_minutes, 24 * 60)
    hrs, _ = divmod(rem_minutes, 60)
    parts = []
    if days:
        parts.append(f"{days}d")
    parts.append(f"{hrs}h")
    return " ".join(parts)


class SlackDMNotifier(Notifier):
    def __init__(self, client, resolver):
        self.client = client
        self.resolver = resolver

    def send(self, ctx):
        slack_user_id = self.resolver.resolve(ctx.reviewer_username, ctx.reviewer_id)
        if not slack_user_id:
            logger.warning(
                "Could not resolve Slack user for GitLab reviewer @%s - skipping reminder",
                ctx.reviewer_username,
            )
            return False

        text = (
            f":bell: *Review reminder*\n"
            f"*Merge request:* <{ctx.mr_url}|{ctx.mr_title}>\n"
            f"*Project:* {ctx.project_name}\n"
            f"*Pending for:* {_format_duration(ctx.pending_hours)}\n\n"
            f"You were requested to review this merge request - please take a look when you can."
        )

        try:
            self.client.chat_postMessage(channel=slack_user_id, text=text)
            return True
        except SlackApiError as exc:
            logger.error("Failed to send Slack DM to @%s: %s", ctx.reviewer_username, exc.response["error"])
            return False
