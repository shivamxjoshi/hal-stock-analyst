import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from io import BytesIO
from pathlib import Path

from .config import DATABASE_PATH, GITHUB_API_URL

ARTIFACT_NAME = "hal-analysis-state"


def _request(url, token, accept="application/vnd.github+json"):
    request = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": accept,
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "hal-stock-analyst",
        },
    )
    return urllib.request.urlopen(request, timeout=30)


def _archive_redirect(url, token):
    request = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "hal-stock-analyst",
        },
    )
    opener = urllib.request.build_opener(_NoRedirect())
    try:
        with opener.open(request, timeout=30) as response:
            return response.geturl()
    except urllib.error.HTTPError as error:
        if error.code not in {301, 302, 303, 307, 308}:
            raise
        location = error.headers.get("Location")
        if not location:
            raise RuntimeError("GitHub artifact response had no download redirect.") from error
        return urllib.parse.urljoin(url, location)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def restore():
    repository = os.getenv("GITHUB_REPOSITORY")
    token = os.getenv("GH_TOKEN") or os.getenv("GITHUB_TOKEN")
    if not repository or not token:
        print("No GitHub repository token configured; starting with local database state.")
        return
    query = urllib.parse.urlencode({"name": ARTIFACT_NAME, "per_page": 10})
    url = f"{GITHUB_API_URL}/repos/{repository}/actions/artifacts?{query}"
    try:
        with _request(url, token) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, json.JSONDecodeError) as error:
        raise RuntimeError(f"Could not list prior GitHub state artifacts: {error}") from error
    artifacts = [
        artifact for artifact in payload.get("artifacts", [])
        if artifact.get("name") == ARTIFACT_NAME and not artifact.get("expired")
    ]
    if not artifacts:
        return
    artifact = max(artifacts, key=lambda item: item["created_at"])
    try:
        archive_url = _archive_redirect(artifact["archive_download_url"], token)
        # GitHub's archive endpoint redirects to a signed URL; do not send the API token there.
        with urllib.request.urlopen(
            urllib.request.Request(archive_url, headers={"User-Agent": "hal-stock-analyst"}),
            timeout=60,
        ) as response:
            archive = BytesIO(response.read())
        with zipfile.ZipFile(archive) as zipped:
            candidates = [name for name in zipped.namelist() if name.endswith("/hal.db") or name == "hal.db"]
            if len(candidates) != 1:
                raise RuntimeError("Prior artifact does not contain exactly one hal.db database.")
            DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
            DATABASE_PATH.write_bytes(zipped.read(candidates[0]))
    except (urllib.error.URLError, zipfile.BadZipFile, KeyError) as error:
        raise RuntimeError(f"Could not restore prior GitHub state artifact: {error}") from error


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in {"restore"}:
        raise SystemExit("Usage: python -m hal_analyst.state_artifact restore")
    restore()


if __name__ == "__main__":
    main()
