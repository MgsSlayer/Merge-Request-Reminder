import logging
import time
from urllib.parse import quote

import requests

import config

logger = logging.getLogger(__name__)


class GitlabApiError(Exception):
    pass


class GitlabClient:
    def __init__(self):
        self.base_url = config.GITLAB_API_URL
        self.session = requests.Session()
        self.session.headers["PRIVATE-TOKEN"] = config.GITLAB_TOKEN
        self.timeout = config.HTTP_TIMEOUT_SECONDS
        self.max_retries = config.MAX_RETRIES

    def _request(self, method, path, params=None):
        url = f"{self.base_url}{path}"
        attempt = 0
        while True:
            attempt += 1
            try:
                response = self.session.request(method, url, params=params, timeout=self.timeout)
            except requests.RequestException as exc:
                if attempt > self.max_retries:
                    raise GitlabApiError(f"{method} {path} failed after {attempt} attempts: {exc}") from exc
                logger.warning("Request error on %s %s (attempt %d): %s", method, path, attempt, exc)
                time.sleep(2 ** attempt)
                continue

            if response.status_code == 429 or response.status_code >= 500:
                if attempt > self.max_retries:
                    raise GitlabApiError(
                        f"{method} {path} failed after {attempt} attempts: HTTP {response.status_code}"
                    )
                retry_after = float(response.headers.get("Retry-After", 2 ** attempt))
                logger.warning(
                    "GitLab returned %d on %s %s (attempt %d), retrying in %.1fs",
                    response.status_code, method, path, attempt, retry_after,
                )
                time.sleep(retry_after)
                continue

            if not response.ok:
                raise GitlabApiError(f"{method} {path} failed: HTTP {response.status_code} {response.text[:200]}")

            return response

    def _paginated_get(self, path, params=None):
        params = dict(params or {})
        params.setdefault("per_page", 100)
        results = []
        page = 1
        while page:
            params["page"] = page
            response = self._request("GET", path, params=params)
            results.extend(response.json())
            next_page = response.headers.get("X-Next-Page")
            page = int(next_page) if next_page else None
        return results

    @staticmethod
    def _encode_id(project_or_group_id):
        # project/group IDs may be numeric or "namespace/path" strings
        return quote(str(project_or_group_id), safe="")

    def get_project(self, project_id):
        response = self._request("GET", f"/projects/{self._encode_id(project_id)}")
        return response.json()

    def list_group_projects(self, group_id):
        return self._paginated_get(
            f"/groups/{self._encode_id(group_id)}/projects",
            params={"include_subgroups": "true", "archived": "false"},
        )

    def list_open_merge_requests(self, project_id):
        return self._paginated_get(
            f"/projects/{self._encode_id(project_id)}/merge_requests",
            params={"state": "opened", "scope": "all"},
        )

    def get_mr_approvals(self, project_id, mr_iid):
        response = self._request(
            "GET", f"/projects/{self._encode_id(project_id)}/merge_requests/{mr_iid}/approvals"
        )
        return response.json()

    def list_mr_notes(self, project_id, mr_iid):
        return self._paginated_get(
            f"/projects/{self._encode_id(project_id)}/merge_requests/{mr_iid}/notes"
        )

    def list_mr_award_emoji(self, project_id, mr_iid):
        return self._paginated_get(
            f"/projects/{self._encode_id(project_id)}/merge_requests/{mr_iid}/award_emoji"
        )

    def get_user(self, user_id):
        response = self._request("GET", f"/users/{self._encode_id(user_id)}")
        return response.json()
