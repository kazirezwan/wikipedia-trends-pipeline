# Wikipedia trends pipeline (Bangla + English)

[![Pipeline + Pages](https://github.com/kazirezwan/wikipedia-trends-pipeline/actions/workflows/pipeline.yml/badge.svg)](https://github.com/kazirezwan/wikipedia-trends-pipeline/actions/workflows/pipeline.yml)

**Live site:** https://kazirezwan.github.io/wikipedia-trends-pipeline/ · refreshed daily

What is Bangladesh reading on Wikipedia today, and what suddenly took off? Every morning this pipeline
pulls the top-viewed articles of **Bangla** and **English** Wikipedia from the Wikimedia Pageviews API,
stores them as partitioned Parquet, and detects spikes against each article's own two-week baseline.

## Pipeline

| Step | Detail |
|---|---|
| Extract | `metrics/pageviews/top/{project}/all-access/{y}/{m}/{d}` with a descriptive User-Agent (Wikimedia API policy), retries on 429/5xx; **404 = not published yet**, recorded and retried the next day |
| Window | first run backfills 30 days; later runs re-check the last 3 days, because day *D* is published during *D+1* |
| Contract | exactly one item, the right project and date, ≥ 100 articles, sorted ranks, non-negative integer views |
| Clean | drop main pages and non-article namespaces in both languages (`Special:`/`বিশেষ:`, `Wikipedia:`/`উইকিপিডিয়া:`…) without dropping titles that merely contain a colon; re-rank real articles |
| Store | `top_articles/project=…/day=…/data.parquet`; a day is replaced atomically and only rewritten when its content changes |
| Marts (DuckDB) | top 25 with 15-day sparklines, trending, new entrants, staying power, top-list volume |

## Spike detection that doesn't cry wolf

A top-1000 list is **censored**: an article missing on a day had *fewer* views than the list's cut-off,
not zero. The baseline therefore imputes absent days with that day's cut-off (an upper bound, which makes
scores conservative). Then:

```
robust_z = (ln(views_today) − median(ln(views_baseline))) / (1.4826 · MAD(ln(views_baseline)) + 0.1)
```

An article is *trending* if `robust_z ≥ 3` and it clears a per-wiki minimum volume. Log scale plus median/MAD
keeps perennially popular pages (with naturally noisy traffic) from being flagged, while a page that jumps
25× is. Tests check exactly that ordering on fixture data.

## Tests

`pytest` (14 tests): namespace filtering in both scripts (8 cases), contract failures, re-ranking and cut-off
capture, idempotent partition writes, spike and newcomer detection (a brand-new story outranks a 25× rise;
steady top pages are not flagged), reruns that change nothing while tolerating unpublished days, and
404/retry handling.

```bash
pip install -r requirements.txt && pytest -q
python -m pipeline.run --store /tmp/s --site /tmp/site --fixtures tests/fixtures --today 2026-12-01
python -m pipeline.run --store store --site _site     # live
```

Data: Wikimedia Foundation pageview data (CC0). MIT licence.
