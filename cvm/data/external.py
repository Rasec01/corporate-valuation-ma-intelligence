"""Inputs from outside the filing set, pinned by SHA-256 so every run uses the same versions.

The SEC documents and Damodaran's files are downloaded once into data/external/ (they are not committed);
`python -m cvm externals` checks them. Each entry records where it came from and when it became public,
so the valuation as of 14 January 2022 can be checked for look-ahead.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from .sources import ROOT

EXTERNAL_DIR = ROOT / "data" / "external"
SEC = "https://www.sec.gov/Archives/edgar/data"
DAMODARAN = "https://pages.stern.nyu.edu/~adamodar/pc"


@dataclass(frozen=True)
class External:
    name: str
    sha256: str
    source: str
    public: str          # when the content became public (proxy: dated 21 March 2022)
    use: str
    committed: bool = False


EXTERNAL = [
    External("ATVI_10Q_2021Q3_xbrl.json", "54408043ab88637ab8b82d3ad8b4b4bbfa89c7a4df88e945223543bba171b2af", f"{SEC}/718877/000162828021021200/", "2021-11-02",
             "Q3 2021 balances and year-to-date flows (trailing twelve months)", committed=True),
    External("atvi_close_2022-01-14.json", "b47cf0ea4655725b282a82becc6337cf950a6ac822952ad00418bbe4c5468562",
             "Yahoo Finance daily history; consistent with the proxy's 45.3% premium for $95.00", "2022-01-14",
             "unaffected share price", committed=True),
    External("damodaran_betas_2022-01.xls", "629c65f67efd27c837cef3d22506203c15499d398149a3b8da195e9ced81b255",
             f"{DAMODARAN}/archives/betas21.xls", "2022-01", "US industry betas, January 2022"),
    External("damodaran_spreads_2022-01.xlsx", "21b3d3644234fbe06a82b538694ea9d33021d08cab22b8813b34869f00f1b4f5",
             f"{DAMODARAN}/archives/bondspreads21.xlsx", "2022-01", "rating and default spreads, January 2022"),
    External("damodaran_implied_erp.xls", "bb4d8da0a371a00af06172ec41dcef35a9ae30d6ab9c03d58ab5d2187e1e406f",
             f"{DAMODARAN}/datasets/histimpl.xls", "2022-01",
             "implied equity risk premium; only the start-of-2022 row is used (the file is updated yearly)"),
    External("ATVI_DEFM14A_2022.htm", "6c5f3a8135405de18ef941e6ff6a4e9387ada28f4dbc5957c3eb2e19bf032b2a",
             f"{SEC}/718877/", "2022-03-21",
             "merger proxy: Allen & Company fairness analysis, management forecasts (benchmark only, after the date)"),
    External("MSFT_10K_FY2024.htm", "33776710bdb7c94de988ab5285736bcf77cdedbaf60003acbccde65e87cdcb9e",
             f"{SEC}/789019/000095017024087843/msft-20240630.htm", "2024-07-30",
             "Note 8: purchase price $75.4bn and its allocation (outcome check only)"),
]


def path(name: str) -> Path:
    return EXTERNAL_DIR / name


def digest(p: Path) -> str:
    """SHA-256 of the file. For JSON, a leading byte-order mark and Windows line endings are ignored
    (PowerShell's Out-File adds both); other files are hashed as downloaded."""
    b = p.read_bytes()
    if p.suffix == ".json":
        b = b.removeprefix(b"\xef\xbb\xbf").replace(b"\r\n", b"\n")
    return hashlib.sha256(b).hexdigest()


def check() -> list[tuple[str, str]]:
    """(name, status) for each input: ok, missing, or changed."""
    out = []
    for e in EXTERNAL:
        p = path(e.name)
        if not p.exists():
            out.append((e.name, "missing"))
        elif digest(p) != e.sha256:
            out.append((e.name, "changed"))
        else:
            out.append((e.name, "ok"))
    return out


def unaffected_price() -> dict:
    return json.loads(path("atvi_close_2022-01-14.json").read_text(encoding="utf-8-sig"))
