"""Wikimedia Pageviews API: daily top-1000 articles per project."""
from __future__ import annotations

import json
import time
from datetime import date
from pathlib import Path

import requests

API = "https://wikimedia.org/api/rest_v1/metrics/pageviews/top/{project}/all-access/{y}/{m:02d}/{d:02d}"
# Wikimedia's API policy asks for a descriptive User-Agent with a way to reach the operator
USER_AGENT = "wikipedia-trends-pipeline/1.0 (+https://github.com/kazirezwan/wikipedia-trends-pipeline/issues)"


class NotYetAvailable(Exception):
    """The day's data has not been published yet (HTTP 404)."""


def fetch_top(project: str, day: date, attempts: int = 5, base_delay: float = 2.0, session=None) -> dict:
    session = session or requests.Session()
    url = API.format(project=project, y=day.year, m=day.month, d=day.day)
    last = None
    for i in range(attempts):
        try:
            r = session.get(url, headers={"User-Agent": USER_AGENT}, timeout=30)
            if r.status_code == 404:
                raise NotYetAvailable(f"{project} {day}")
            if r.status_code == 429 or r.status_code >= 500:
                raise requests.HTTPError(f"HTTP {r.status_code}")
            r.raise_for_status()
            return r.json()
        except NotYetAvailable:
            raise
        except (requests.RequestException, ValueError) as e:
            last = e
            if i < attempts - 1:
                time.sleep(base_delay * 2**i)
    raise RuntimeError(f"giving up on {url}: {last}")


def load_fixture(fixtures: Path, project: str, day: date) -> dict:
    p = fixtures / f"{project}_{day.isoformat()}.json"
    if not p.exists():
        raise NotYetAvailable(f"{project} {day}")
    return json.loads(p.read_text())
