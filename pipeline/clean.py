"""Contract + cleaning for the top-articles payload."""
from __future__ import annotations

from datetime import date

import pandas as pd

# namespaces that are not encyclopedia articles (English names are valid on every wiki)
NON_ARTICLE_NS = {
    "Special", "Wikipedia", "File", "Image", "Talk", "User", "User_talk", "Template", "Help", "Category", "Portal",
    "Draft", "MediaWiki", "Module", "Wikipedia_talk", "Template_talk",
    "বিশেষ", "উইকিপিডিয়া", "চিত্র", "আলাপ", "ব্যবহারকারী", "ব্যবহারকারী_আলাপ", "টেমপ্লেট", "সাহায্য", "বিষয়শ্রেণী",
    "প্রবেশদ্বার", "মিডিয়াউইকি", "মডিউল", "খসড়া",
}
MAIN_PAGES = {"Main_Page", "প্রধান_পাতা", "-", "Undefined", "undefined"}


class ContractError(ValueError):
    pass


def validate(payload: dict, project: str, day: date) -> list[dict]:
    items = payload.get("items")
    if not isinstance(items, list) or len(items) != 1:
        raise ContractError(f"{project} {day}: expected exactly one item")
    it = items[0]
    if it.get("project") != project:
        raise ContractError(f"project mismatch {it.get('project')} != {project}")
    if (int(it["year"]), int(it["month"]), int(it["day"])) != (day.year, day.month, day.day):
        raise ContractError(f"{project}: payload is for {it['year']}-{it['month']}-{it['day']}, asked for {day}")
    arts = it.get("articles", [])
    if len(arts) < 100:
        raise ContractError(f"{project} {day}: only {len(arts)} articles")
    ranks = [a["rank"] for a in arts]
    if ranks != sorted(ranks) or any(not isinstance(a.get("views"), int) or a["views"] < 0 for a in arts):
        raise ContractError(f"{project} {day}: ranks unsorted or invalid view counts")
    return arts


def is_article(title: str) -> bool:
    if title in MAIN_PAGES:
        return False
    ns = title.split(":", 1)[0] if ":" in title else None
    return ns not in NON_ARTICLE_NS


def to_frame(articles: list[dict], project: str, day: date) -> pd.DataFrame:
    df = pd.DataFrame(articles)[["article", "views", "rank"]]
    df["threshold_views"] = int(df["views"].min())  # the last listed article's views: any absent article had fewer
    df = df[df["article"].map(is_article)].copy()
    df["article_rank"] = range(1, len(df) + 1)  # rank among real articles
    df.insert(0, "project", project)
    df.insert(1, "day", pd.Timestamp(day))
    return df.reset_index(drop=True)
