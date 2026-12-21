"""
Command line.

    python -m cvm panel                       build the cited panel from the filings into data/panel.duckdb
    python -m cvm show ATVI --as-of 2022-01-14 print a company's panel as it stood on a date
    python -m cvm xbrl-check ATVI              compare extracted values with SEC XBRL (needs SEC_USER_AGENT)
"""
from __future__ import annotations

import argparse
from datetime import date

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
    from .data.sources import annual_facts, fetch_company_facts, XBRL_TAGS
    cik = next(f.cik for f in filings(a.ticker))
    facts = fetch_company_facts(cik)
    latest = panel.latest(panel.build(filings(a.ticker))[0])
    n = ok = 0
    for concept in XBRL_TAGS:
        for fy, x in sorted(annual_facts(facts, concept).items()):
            o = latest.get((a.ticker, concept, fy))
            if not o:
                continue
            n += 1
            same = abs(o.value - x["value"]) <= 0.005 * max(abs(x["value"]), 1)
            ok += same
            if not same:
                print(f"  {concept} {fy}: extracted {o.value:,.0f} (p.{o.page}) vs XBRL {x['value']:,.0f} ({x['tag']})")
    print(f"{ok} of {n} extracted values equal the SEC XBRL value")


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
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
