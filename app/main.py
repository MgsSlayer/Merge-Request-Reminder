import logging

from slack_sdk import WebClient

import config
from notifiers.slack import SlackDMNotifier
from services.gitlab_client import GitlabClient
from services.reviewer_resolver import ReviewerResolver
from services.runner import run_once


def _setup_logging():
    logging.basicConfig(
        level=getattr(logging, config.LOG_LEVEL, logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def main():
    _setup_logging()
    config.validate()

    gitlab_client = GitlabClient()
    slack_client = WebClient(token=config.SLACK_BOT_TOKEN)
    resolver = ReviewerResolver(gitlab_client, slack_client)
    notifiers = [SlackDMNotifier(slack_client, resolver)]

    run_once(gitlab_client, notifiers)


if __name__ == "__main__":
    main()
