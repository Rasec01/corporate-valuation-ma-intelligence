"""DuckDB store for the panel: one file, queryable with SQL, rebuilt from the filings by `python -m cvm panel`."""
from __future__ import annotations

from dataclasses import asdict
from pathlib import Path

import duckdb
import pandas as pd

from .panel import CheckRecord, Observation
from .sources import FILINGS, ROOT

DB = ROOT / "data" / "panel.duckdb"


def write(obs: list[Observation], checks: list[CheckRecord], path: Path = DB) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(path))
    filings = pd.DataFrame([{**asdict(f), "filed": f.filed} for f in FILINGS])
    observations = pd.DataFrame([o.as_dict() for o in obs])
    observations["filed"] = pd.to_datetime(observations["filed"]).dt.date
    check_df = pd.DataFrame([asdict(c) for c in checks],
                            columns=["ticker", "doc_id", "name", "period", "status", "difference"])
    for name, df in [("filings", filings), ("observations", observations), ("checks", check_df)]:
        con.register("df", df)
        con.execute(f"CREATE OR REPLACE TABLE {name} AS SELECT * FROM df")
        con.unregister("df")
    # the latest value of each company-year, as restated
    con.execute("""
        CREATE OR REPLACE VIEW latest AS
        SELECT * EXCLUDE (rn) FROM (
            SELECT *, row_number() OVER (PARTITION BY ticker, concept, fiscal_year ORDER BY filed DESC) AS rn
            FROM observations) WHERE rn = 1""")
    con.close()
    return path


def connect(path: Path = DB) -> duckdb.DuckDBPyConnection:
    return duckdb.connect(str(path), read_only=True)


def as_of_sql(when: str) -> str:
    """SQL for the panel as it stood on a date (ISO), e.g. as_of_sql('2022-01-14')."""
    return f"""
        SELECT * EXCLUDE (rn) FROM (
            SELECT *, row_number() OVER (PARTITION BY ticker, concept, fiscal_year ORDER BY filed DESC) AS rn
            FROM observations WHERE filed <= DATE '{when}') WHERE rn = 1"""
