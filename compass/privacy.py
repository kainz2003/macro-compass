"""Privacy guard for workflows that commit or deploy private data (Yahoo data, portfolio-derived files).

The site is private only when it is served exclusively through Cloudflare Pages behind Cloudflare Access. A private
GitHub repository does not make a GitHub Pages site private: if GitHub Pages is enabled for this repository, the
`docs/` folder would be published on a public URL. This guard checks the GitHub Pages API and fails the step when
Pages is enabled (or the status cannot be confirmed), before anything private is committed or deployed.

    python -m compass.privacy            (uses GITHUB_TOKEN and GITHUB_REPOSITORY; exit 1 if not private)
"""
from __future__ import annotations

import json
import os
import sys


def check(pages_status: int | None) -> dict:
    if pages_status == 404:
        return {"private": True, "reason": "GitHub Pages is disabled for this repository; the site is served only via Cloudflare Access"}
    if pages_status == 200:
        return {"private": False, "reason": "GitHub Pages is ENABLED for this repository: docs/ would be public. Disable it under "
                                            "Settings > Pages before private data is committed or deployed"}
    return {"private": False, "reason": f"could not confirm the GitHub Pages status (HTTP {pages_status}); refusing to proceed"}


def pages_status() -> int | None:
    import requests
    repo, tok = os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GITHUB_TOKEN")
    if not repo or not tok:
        return None
    try:
        r = requests.get(f"https://api.github.com/repos/{repo}/pages", timeout=20,
                         headers={"authorization": f"Bearer {tok}", "accept": "application/vnd.github+json"})
        return r.status_code
    except Exception:  # noqa: BLE001
        return None


def main():
    res = check(pages_status())
    print(json.dumps(res))
    return 0 if res["private"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
