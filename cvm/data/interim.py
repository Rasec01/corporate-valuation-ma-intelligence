"""
Interim (10-Q) figures and trailing twelve months.

The valuation as of 14 January 2022 cannot use Activision's 2021 10-K (filed 25 February 2022), so its latest
information is the 2021 third-quarter 10-Q, filed 2 November 2021. Its XBRL facts are kept in
data/external/ATVI_10Q_2021Q3_xbrl.json with the accession number they came from.

Trailing twelve months to the quarter end = last fiscal year + this year to date - last year to date.
"""
from __future__ import annotations

import json
from pathlib import Path

from .sources import ROOT

ATVI_Q3_2021 = ROOT / "data" / "external" / "ATVI_10Q_2021Q3_xbrl.json"

FLOW_TAGS = {
    "revenue": "Revenue", "operating_income": "OperatingIncomeLoss", "pretax_income": "PretaxIncome",
    "income_tax": "IncomeTaxExpenseBenefit", "net_income": "NetIncomeLoss", "rnd": "ResearchAndDevelopmentExpense",
    "selling_marketing": "SellingAndMarketingExpense", "general_admin": "GeneralAndAdministrativeExpense",
    "depreciation_amortization": "DepreciationAndAmortization", "share_based_comp": "ShareBasedCompensation",
    "cfo": "NetCashProvidedByUsedInOperatingActivities", "capex": "PaymentsToAcquirePropertyPlantAndEquipment",
}
STOCK_TAGS = {"cash": "CashAndCashEquivalentsAtCarryingValue", "total_assets": "Assets",
              "total_liabilities": "Liabilities", "total_equity": "StockholdersEquity",
              "long_term_debt": "LongTermDebtNoncurrent"}


def load(path: Path = ATVI_Q3_2021) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _fact(doc: dict, tag: str, start: str | None, end: str) -> float | None:
    for f in doc["facts"]:
        if f["tag"] == tag and f["start"] == start and f["end"] == end:
            return f["value"]
    return None


def ttm(doc: dict, annual: dict[str, float], quarter_end: str = "2021-09-30") -> dict[str, dict]:
    """
    Trailing-twelve-month flows and quarter-end balances.

    `annual` holds last fiscal year's values by concept (from the cited panel). Each result records the three
    inputs, so the figure can be traced back to the 10-K and the 10-Q.
    """
    y = int(quarter_end[:4])
    ytd, prior_ytd = (f"{y}-01-01", quarter_end), (f"{y - 1}-01-01", f"{y - 1}{quarter_end[4:]}")
    out: dict[str, dict] = {}
    for concept, tag in FLOW_TAGS.items():
        a, b, c = annual.get(concept), _fact(doc, tag, *ytd), _fact(doc, tag, *prior_ytd)
        if None in (a, b, c):
            continue
        out[concept] = {"value": a + b - c, "last_fiscal_year": a, "ytd": b, "prior_ytd": c}
    for concept, tag in STOCK_TAGS.items():
        v = _fact(doc, tag, None, quarter_end)
        if v is not None:
            out[concept] = {"value": v, "as_of": quarter_end}
    return out
