"""
Command line.

    python -m cvm panel                       build the cited panel from the filings into data/panel.duckdb
    python -m cvm show ATVI --as-of 2022-01-14 print a company's panel as it stood on a date
    python -m cvm xbrl-check ATVI              compare extracted values with SEC XBRL (needs SEC_USER_AGENT)
"""
from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path

import pandas as pd

from .data import panel, store
from .data.sources import filings

SHOW = ["revenue", "operating_income", "pretax_income", "income_tax", "net_income", "eps_diluted",
        "depreciation_amortization", "cfo", "capex", "cash", "total_assets", "total_liabilities", "total_equity"]


def cmd_panel(_):
    obs, checks = panel.build(filings())
    path = store.write(obs, checks)
    c = panel.consistency(obs)
    status = {s: sum(x.status == s for x in checks) for s in ("pass", "fail", "skipped")}
    print(f"{len(obs)} cited values from {len(filings())} filings -> {path}")
    print(f"identity checks: {status['pass']} passed, {status['fail']} failed, {status['skipped']} not applicable")
    print(f"company-years reported in more than one filing: {c['reported_more_than_once']}, "
          f"identical in each: {c['identical']}, different: {c['differ']}")
    for r in panel.restatements(obs):
        print("  restated:", r["ticker"], r["fiscal_year"], r["concept"], r["versions"])


def cmd_show(a):
    con = store.connect()
    sql = store.as_of_sql(a.as_of) if a.as_of else "SELECT * FROM latest"
    df = con.execute(f"SELECT concept, fiscal_year, value, doc_id, page, quote FROM ({sql}) WHERE ticker = ?",
                     [a.ticker]).df()
    if df.empty:
        print("no data")
        return
    wide = df.pivot(index="concept", columns="fiscal_year", values="value")
    wide = wide.reindex([c for c in SHOW if c in wide.index] + [c for c in wide.index if c not in SHOW])
    print(f"{a.ticker}" + (f" as of {a.as_of}" if a.as_of else " (latest)") + ", values in millions except per share")
    per_share = wide.index.str.startswith("eps")
    wide.loc[~per_share] = wide.loc[~per_share] / 1e6
    print(wide.round(2).to_string())


def cmd_xbrl(a):
    """Every value extracted from a 10-K against the XBRL the same 10-K filed with the SEC."""
    from .data.sources import XBRL_TAGS, fetch_company_facts, filing_value
    fs = filings(a.ticker)
    facts = fetch_company_facts(fs[0].cik)
    fye = {f.doc_id: f.fiscal_year_end for f in fs}
    obs, _ = panel.build(fs)
    n = ok = 0
    missing: dict[str, int] = {}
    for o in obs:
        if o.concept not in XBRL_TAGS:
            continue
        x = filing_value(facts, o.concept, o.filed.isoformat(), f"{o.fiscal_year}-{fye[o.doc_id]}")
        if x is None:
            missing[o.concept] = missing.get(o.concept, 0) + 1
            continue
        n += 1
        tol = 0.005 if o.concept.startswith("eps") else 0.5
        if abs(o.value - x[0]) <= tol:
            ok += 1
        else:
            print(f"  {o.concept} {o.fiscal_year} ({o.doc_id} p.{o.page}): extracted {o.value:,.2f} vs XBRL {x[0]:,.2f} ({x[1]})")
    print(f"{ok} of {n} extracted values equal what the same filing reported in XBRL")
    if missing:
        print("not in the SEC's standard-taxonomy facts (e.g. a company-specific tag):", missing)


def cmd_externals(a):
    from .data import external
    rows = external.check()
    for name, status in rows:
        print(f"{name}: {status}")
    bad = [n for n, st in rows if st != "ok"]
    if bad:
        raise SystemExit(f"{len(bad)} input(s) missing or changed; see data/external and cvm/data/external.py")


def cmd_model(a):
    from .model.excel import recalc_check, write
    from .model.forecast import Model
    m = Model()
    rows = ["Total net revenues", "Operating income", "Operating margin", "Net income", "Diluted EPS ($)",
            "Free cash flow"]
    t = m.table().loc[rows]
    with pd.option_context("display.width", 200):
        print(t.map(lambda v: "" if v != v else f"{v:.1%}" if abs(v) < 1 else f"{v:,.2f}" if abs(v) < 10
                    else f"{v:,.0f}").to_string())
    c = m.checks()
    print(f"2021E vs company outlook: revenue {c['revenue_2021E_vs_outlook']:+.0f}m, "
          f"EPS {c['eps_2021E_vs_outlook']:+.2f}; balance sheet balances (max gap {c['max_balance_sheet_gap']:.1e})")
    path = write(a.out)
    print(f"workbook with live formulas -> {path}")
    if a.check:
        r = recalc_check(m)
        if "skipped" in r:
            print("recalculation check skipped:", r["skipped"])
        else:
            print(f"recalculated in LibreOffice: {r['compared']} formula cells, largest relative difference "
                  f"from Python {r['max_rel_error']:.1e}")
            if not r["ok"]:
                raise SystemExit(f"workbook and model disagree at {r['worst']}")


def main():
    ap = argparse.ArgumentParser(prog="cvm")
    sub = ap.add_subparsers(required=True)
    sub.add_parser("panel").set_defaults(fn=cmd_panel)
    s = sub.add_parser("show")
    s.add_argument("ticker")
    s.add_argument("--as-of", help="ISO date: only filings published by then")
    s.set_defaults(fn=cmd_show)
    x = sub.add_parser("xbrl-check")
    x.add_argument("ticker")
    x.set_defaults(fn=cmd_xbrl)
    sub.add_parser("externals").set_defaults(fn=cmd_externals)
    mo = sub.add_parser("model")
    mo.add_argument("--out", default=str(Path("outputs") / "ATVI_model.xlsx"))
    mo.add_argument("--check", action="store_true", help="recalculate in LibreOffice and compare with Python")
    mo.set_defaults(fn=cmd_model)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
