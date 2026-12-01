import copy
import json
from datetime import date
from pathlib import Path

import pytest
import requests

from pipeline import extract
from pipeline.clean import ContractError, is_article, to_frame, validate
from pipeline.run import run
from pipeline.store import write_day
from pipeline.trends import build

FIX = Path(__file__).parent / "fixtures"
D = date(2026, 11, 30)


def payload(project="en.wikipedia", d=D):
    return json.loads((FIX / f"{project}_{d.isoformat()}.json").read_text())


@pytest.mark.parametrize("title, ok", [
    ("Main_Page", False), ("প্রধান_পাতা", False), ("Special:Search", False), ("বিশেষ:অনুসন্ধান", False),
    ("-", False), ("Wikipedia:Featured_pictures", False), ("Star_Wars:_Episode_IV_–_A_New_Hope", True), ("নিবন্ধ_1", True),
])
def test_non_articles_are_filtered(title, ok):
    assert is_article(title) is ok


def test_contract():
    assert len(validate(payload(), "en.wikipedia", D)) >= 100
    with pytest.raises(ContractError, match="asked for"):
        validate(payload(), "en.wikipedia", date(2026, 11, 29))
    with pytest.raises(ContractError, match="project mismatch"):
        validate(payload(), "bn.wikipedia", D)
    p = copy.deepcopy(payload())
    p["items"][0]["articles"][0], p["items"][0]["articles"][1] = p["items"][0]["articles"][1], p["items"][0]["articles"][0]
    with pytest.raises(ContractError, match="unsorted"):
        validate(p, "en.wikipedia", D)


def test_frame_ranks_and_threshold():
    df = to_frame(validate(payload(), "en.wikipedia", D), "en.wikipedia", D)
    assert "Main_Page" not in set(df["article"]) and list(df["article_rank"]) == list(range(1, len(df) + 1))
    assert df["threshold_views"].nunique() == 1 and (df["views"] >= df["threshold_views"]).all()


def test_write_day_is_idempotent(tmp_path):
    df = to_frame(validate(payload(), "en.wikipedia", D), "en.wikipedia", D)
    assert write_day(tmp_path, df) is True
    assert write_day(tmp_path, df) is False
    assert not (tmp_path / "_staging").exists()


def test_spike_and_newcomer_detection(tmp_path):
    run(tmp_path / "s", tmp_path / "site", fixtures=FIX, today=date(2026, 12, 1))
    m = build(tmp_path / "s")
    en = m["trending"][m["trending"]["project"] == "en.wikipedia"]
    assert list(en["article"][:2]) == ["Breaking_story", "Article_150"]  # brand-new story beats a 25x rise
    assert (en["robust_z"] >= 3).all()
    assert "Breaking_story" in set(m["newcomers"]["article"])
    assert "Article_1" not in set(en["article"])  # always-popular pages are not "trending"
    top = m["top"][m["top"]["project"] == "bn.wikipedia"]
    assert len(top) == 25 and all(len(s) == 15 for s in top["series"])  # 14-day baseline + today


def test_rerun_changes_nothing_and_missing_days_are_tolerated(tmp_path):
    first = run(tmp_path / "s", tmp_path / "site", fixtures=FIX, today=date(2026, 12, 1))
    assert first["loaded"] == 32 and first["not_yet_available"] == 28  # fixtures cover 16 of the 30 backfill days
    again = run(tmp_path / "s", tmp_path / "site", fixtures=FIX, today=date(2026, 12, 1))
    assert again["loaded"] == 0
    meta = json.loads((tmp_path / "site" / "data" / "meta.json").read_text())
    assert meta["overall"]["days"] == 16 and meta["projects"] == ["bn.wikipedia", "en.wikipedia"]


class R:
    def __init__(self, code, body=None):
        self.status_code, self.body = code, body

    def json(self):
        return self.body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))


class S:
    def __init__(self, seq):
        self.seq = list(seq)

    def get(self, *a, **k):
        x = self.seq.pop(0)
        if isinstance(x, Exception):
            raise x
        return x


def test_extract_404_means_not_yet_and_5xx_retries():
    with pytest.raises(extract.NotYetAvailable):
        extract.fetch_top("en.wikipedia", D, session=S([R(404)]), base_delay=0)
    assert extract.fetch_top("en.wikipedia", D, session=S([R(503), requests.Timeout(), R(200, {"items": []})]), base_delay=0) == {"items": []}
