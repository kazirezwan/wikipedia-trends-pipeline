"""python -m pipeline.run --store store --site _site [--fixtures DIR --today YYYY-MM-DD]"""
from __future__ import annotations

import argparse
import json
import shutil
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from pipeline import extract
from pipeline.clean import to_frame, validate
from pipeline.store import TABLE, has_day, write_day
from pipeline.trends import build

PROJECTS = ["bn.wikipedia", "en.wikipedia"]
BACKFILL_DAYS = 30
SITE_SRC = Path(__file__).resolve().parents[1] / "site"


def run(store: Path, site: Path, fixtures: Path | None = None, today: date | None = None) -> dict:
    today = today or datetime.now(UTC).date()
    first = not (store / TABLE).exists()
    # backfill a month once; afterwards re-check the last 3 days (data for D appears during D+1)
    days = [today - timedelta(days=k) for k in range(1, (BACKFILL_DAYS if first else 3) + 1)]
    stats = {"loaded": 0, "unchanged": 0, "not_yet_available": 0, "skipped_existing": 0}
    for project in PROJECTS:
        for d in sorted(days):
            if has_day(store, project, d) and d < today - timedelta(days=2):
                stats["skipped_existing"] += 1
                continue
            try:
                payload = extract.load_fixture(fixtures, project, d) if fixtures else extract.fetch_top(project, d)
            except extract.NotYetAvailable:
                stats["not_yet_available"] += 1
                continue
            changed = write_day(store, to_frame(validate(payload, project, d), project, d))
            stats["loaded" if changed else "unchanged"] += 1
    marts = build(store)
    publish(marts, site, {**stats, "run_at": datetime.now(UTC).isoformat(timespec="seconds"), "today": today.isoformat()})
    return {**stats, "overall": marts["overall"]}


def publish(marts: dict, out: Path, run_stats: dict) -> None:
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(SITE_SRC, out)
    (out / "data").mkdir(exist_ok=True)
    names = ["top", "trending", "newcomers", "persistent", "volume"]
    for n in names:
        (out / "data" / f"{n}.json").write_text(marts[n].to_json(orient="records", date_format="iso", force_ascii=False))
    meta = {
        "dataset": "wikipedia_top_articles_daily",
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "source": "Wikimedia Pageviews API (top endpoint, all-access)",
        "grain": "one row per project, day and article in that day's top list (non-article pages removed)",
        "projects": PROJECTS,
        "overall": marts["overall"],
        "row_counts": {n: len(marts[n]) for n in names},
        "schema": marts["schema"],
        "last_run": run_stats,
    }
    (out / "data" / "meta.json").write_text(json.dumps(meta, indent=1, default=str, ensure_ascii=False))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--store", default="store")
    ap.add_argument("--site", default="_site")
    ap.add_argument("--fixtures", default=None)
    ap.add_argument("--today", default=None)
    a = ap.parse_args()
    today = date.fromisoformat(a.today) if a.today else None
    print(json.dumps(run(Path(a.store), Path(a.site), Path(a.fixtures) if a.fixtures else None, today), indent=1, default=str, ensure_ascii=False))
