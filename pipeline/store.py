"""Parquet store partitioned by project and day; a day is replaced atomically (idempotent)."""
from __future__ import annotations

import shutil
from pathlib import Path

import pandas as pd

TABLE = "top_articles"


def day_dir(store: Path, project: str, day) -> Path:
    return store / TABLE / f"project={project}" / f"day={pd.Timestamp(day).date().isoformat()}"


def has_day(store: Path, project: str, day) -> bool:
    return (day_dir(store, project, day) / "data.parquet").exists()


def write_day(store: Path, df: pd.DataFrame) -> bool:
    """Returns True if the partition content changed."""
    project, day = df["project"].iloc[0], df["day"].iloc[0]
    target = day_dir(store, project, day)
    out = df.drop(columns=["project", "day"]).reset_index(drop=True)
    if (target / "data.parquet").exists():
        old = pd.read_parquet(target / "data.parquet")
        if old.equals(out):
            return False
    tmp = store / "_staging" / target.name
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    out.to_parquet(tmp / "data.parquet", index=False, compression="zstd")
    if target.exists():
        shutil.rmtree(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp.rename(target)
    shutil.rmtree(store / "_staging", ignore_errors=True)
    return True


def glob_expr(store: Path) -> str:
    return f"read_parquet('{store / TABLE}/*/*/data.parquet', hive_partitioning = true)"
