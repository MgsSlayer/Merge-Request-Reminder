# MR_reminder

Watches open merge requests on GitLab.com and DMs assigned reviewers on Slack once they've
gone too long without reviewing. Runs as a scheduled GitLab CI/CD pipeline. It's stateless, with no
database and no persistent storage.

## How it works

- Runs as a single pass, triggered on a schedule by a GitLab CI/CD Pipeline Schedule (e.g. once
  a day). Every invocation is independent, and nothing is remembered between runs.
- Polls the configured GitLab project(s)/group for open merge requests, and reads each MR's
  assigned `reviewers` (not `assignees`).
- A reviewer counts as done if they've approved the MR, (if `COUNT_COMMENTS_AS_REVIEWED=true`)
  left a comment on it, or (if `COUNT_THUMBSUP_AS_REVIEWED=true`) reacted to the MR with a 👍.
  Those reviewers are skipped.
- For everyone else, "how long have they been pending" is derived from GitLab's own data each
  run: it looks for the "requested review from @user" system note GitLab posts on the MR and
  uses its timestamp. GitLab doesn't document that note's exact wording, so the match is
  tolerant (looks for the reviewer's `@username` inside any review-request note) rather than an
  exact string; if no matching note is found at all, it falls back to the MR's creation time so
  a reviewer is never silently skipped.
- Anyone pending longer than `REMIND_AFTER_HOURS` gets a Slack DM, unconditionally,
  every time the pipeline runs.

### About duplicate reminders

There's no state, so there's no in-app protection against sending the same reminder twice. The
**pipeline schedule itself is the only throttle**. If the schedule runs once a day, each pending
reviewer gets reminded at most once a day, by construction. But if the pipeline is run again
outside its schedule (manually via "Run pipeline", a retry, a second overlapping schedule),
anyone still over threshold will be reminded again immediately, and nothing stops that. Keep to a
single schedule and avoid manual reruns in normal operation if that matters to you.

## Configuration

All configuration is via environment variables, set as GitLab CI/CD variables (see below).

| Variable | Required | Default | Notes |
|---|---|---|---|
| `GITLAB_API_TOKEN` | yes | none | Project/Group Access Token, `read_api` scope |
| `SLACK_API_TOKEN` | yes | none | Slack bot token, scopes `chat:write` + `users:read.email` |
| `GITLAB_PROJECTS` | one of this or `GITLAB_GROUP` | none | Comma-separated project IDs or `namespace/path` strings |
| `GITLAB_GROUP` | one of this or `GITLAB_PROJECTS` | none | Expands to every project in the group |
| `GITLAB_API_URL` | no | `https://gitlab.com/api/v4` | |
| `REMIND_AFTER_HOURS` | no | `24` | How long a reviewer can be pending before they're reminded |
| `INCLUDE_DRAFT_MRS` | no | `false` | Whether draft MRs are considered |
| `COUNT_COMMENTS_AS_REVIEWED` | no | `true` | A reviewer's own comment counts as completing their review |
| `COUNT_THUMBSUP_AS_REVIEWED` | no | `false` | A reviewer's 👍 (`thumbsup`) reaction on the MR counts as completing their review |
| `TEAM_EMAILS` | no | `[]` | JSON array of emails, e.g. `["person@company.com"]`, matched to reviewers by derived username (see below) |
| `USERNAME_PREFIX` | no | `` (empty) | Org-wide GitLab username prefix (e.g. `acme-`) used when deriving a username from an email in `TEAM_EMAILS` |
| `LOG_LEVEL` | no | `INFO` | |
| `HTTP_TIMEOUT_SECONDS` | no | `15` | Per-request timeout for GitLab calls |
| `MAX_RETRIES` | no | `3` | Retries on GitLab 429/5xx responses |

### GitLab token

Create a **Project or Group Access Token** (Settings → Access Tokens), not a personal token,
so it isn't tied to an individual's account. `read_api` scope and the `Reporter` role are enough.
Use a Group Access Token instead of a Project one if you're setting `GITLAB_GROUP`. Note
GitLab.com enforces a token expiry, so plan to rotate it before it lapses.

### Slack app

Create a Slack app with a bot token, scopes `chat:write` and `users:read.email`. Reminders are
sent as bot DMs (`chat.postMessage` to the reviewer's Slack user id). To find that id, each
reviewer's email is looked up via Slack's `users.lookupByEmail`.

The email itself comes from `TEAM_EMAILS`, a plain list of known emails, not a map keyed by
username. For each email in the list, its GitLab username is *derived* rather than configured by
hand: the part before `@`, both with `USERNAME_PREFIX` prepended and without it, are both
checked against each reviewer's actual GitLab username. E.g. with `USERNAME_PREFIX=acme-`
and `"jane.doe@example.com"` in the list, a reviewer whose username is either
`acme-jane.doe` or plain `jane.doe` will match. If nothing in the list matches, it
falls back to the reviewer's GitLab profile `public_email` field (most people don't set one, so
`TEAM_EMAILS` is the mechanism to actually rely on). Either way, the email must exactly match
the one the reviewer's Slack account is registered under. Unresolvable reviewers are logged and
skipped, not fatal.

## Local development

```
python3 -m venv venv
source venv/bin/activate
pip install -r python/requirements.txt

cp .env.example .env   # then fill in your values
set -a; source .env; set +a

cd app
python main.py
```

## Running as a scheduled pipeline

1. In your GitLab project, go to **Settings → CI/CD → Variables** and add (masked, protected):
   `GITLAB_API_TOKEN`, `SLACK_API_TOKEN`, `GITLAB_PROJECTS` (or `GITLAB_GROUP`), and any of the
   optional variables above you want to override (e.g. `TEAM_EMAILS`,
   `REMIND_AFTER_HOURS`).
2. Go to **Build → Pipeline schedules → New schedule** and set the cron interval you want
   reminders to run at (e.g. `0 9 * * *` for once a day at 9am). This interval is your real
   reminder frequency. There's no separate app-level setting for it.
3. The `remind` job in [.gitlab-ci.yml](.gitlab-ci.yml) only runs when triggered by that
   schedule (`$CI_PIPELINE_SOURCE == "schedule"`), not on every push. It installs
   `python/requirements.txt` and runs `app/main.py` directly in a plain `python:3.12-slim` image,
   so there's no container image to build or maintain.
4. `resource_group: mr-reminder` prevents two scheduled runs from overlapping if one is still
   running when the next is due.
