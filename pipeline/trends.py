"""Trend marts: top articles, spikes against a robust baseline, persistence, new entrants."""
from __future__ import annotations

from pathlib import Path

import duckdb

from pipeline.store import glob_expr

BASELINE_DAYS = 14


def build(store: Path) -> dict:
    con = duckdb.connect()
    con.execute(f"create table t as select project, cast(day as date) as day, article, views, article_rank, threshold_views from {glob_expr(store)}")
    con.execute("create table latest as select project, max(day) as day from t group by project")
    # dense article x day grid for the baseline window; absent days are imputed with that day's list threshold
    # (an upper bound on the true views), which makes spike scores conservative
    con.execute(f"""
        create table grid as
        with days as (select distinct project, day, threshold_views from t),
             cand as (select t.project, t.article from t join latest l using (project, day))
        select c.project, c.article, d.day, coalesce(t.views, d.threshold_views) as views, t.views is not null as listed
        from cand c join days d using (project)
        join latest l on l.project = c.project
        left join t on t.project = c.project and t.article = c.article and t.day = d.day
        where d.day between l.day - interval {BASELINE_DAYS} day and l.day""")
    con.execute("""
        create table scored as
        with base as (
            select g.project, g.article,
                   median(views) filter (where g.day < l.day) as baseline,
                   count(*) filter (where listed and g.day < l.day) as days_listed_before,
                   max(views) filter (where g.day = l.day) as views_today
            from grid g join latest l using (project) group by all),
        logs as (
            select g.project, g.article, median(ln(views)) as med_log
            from grid g join latest l using (project) where g.day < l.day group by all),
        mad as (
            select g.project, g.article, median(abs(ln(g.views) - lg.med_log)) as mad_log
            from grid g join latest l using (project) join logs lg using (project, article) where g.day < l.day group by all)
        select b.project, b.article, b.views_today, b.baseline, b.days_listed_before,
               round(b.views_today / greatest(b.baseline, 1), 2) as ratio,
               round((ln(b.views_today) - lg.med_log) / (1.4826 * m.mad_log + 0.1), 2) as robust_z
        from base b join logs lg using (project, article) join mad m using (project, article)""")
    q = lambda sql: con.execute(sql).df()  # noqa: E731
    top = q("""
        select t.project, t.article, t.views, t.article_rank, s.ratio, s.days_listed_before
        from t join latest l using (project, day) left join scored s using (project, article)
        where t.article_rank <= 25 order by project, article_rank""")
    spark = q("""
        select g.project, g.article, list(g.views order by g.day) as series
        from grid g join (select project, article from t join latest using (project, day) where article_rank <= 25) k using (project, article)
        group by all""")
    trending = q("""
        select project, article, views_today, round(baseline) as baseline, ratio, robust_z, days_listed_before
        from scored where views_today >= (case when project = 'en.wikipedia' then 5000 else 300 end) and robust_z >= 3
        qualify row_number() over (partition by project order by robust_z desc, ratio desc) <= 20
        order by project, robust_z desc""")
    newcomers = q(f"""
        select project, article, views_today from scored
        where days_listed_before = 0 and (select count(distinct day) from t t2 where t2.project = scored.project) > {BASELINE_DAYS // 2}
        qualify row_number() over (partition by project order by views_today desc) <= 15
        order by project, views_today desc""")
    persistent = q("""
        with w as (select t.* from t join latest l using (project) where t.day > l.day - interval 30 day)
        select project, article, count(*) filter (where article_rank <= 100) as days_in_top100, sum(views) as views_30d
        from w group by project, article having days_in_top100 >= 1
        qualify row_number() over (partition by project order by days_in_top100 desc, views_30d desc) <= 15
        order by project, days_in_top100 desc, views_30d desc""")
    volume = q("select project, day, sum(views) as top_list_views, count(*) as articles from t group by all order by project, day")
    overall = con.execute("select count(*), count(distinct day), min(day), max(day), count(distinct project) from t").fetchall()[0]
    schema = [{"name": r[0], "type": r[1]} for r in con.execute("describe t").fetchall()]
    return {"top": top.merge(spark, on=["project", "article"], how="left"), "trending": trending, "newcomers": newcomers,
            "persistent": persistent, "volume": volume, "schema": schema,
            "overall": {"rows": overall[0], "days": overall[1], "first_day": str(overall[2]), "last_day": str(overall[3]), "projects": overall[4]}}
