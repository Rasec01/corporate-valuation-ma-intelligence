"""
Where the data comes from.

Filings: the companies' 10-Ks, as distributed by FinanceBench (copies of the SEC filings), each pinned by SHA-256
and dated by its filing date, which is read from the signature page and recorded here so the panel can be rebuilt
as it stood on any date.

EDGAR: the SEC's XBRL "company facts" API, used to cross-check the values extracted from the PDFs. The SEC asks
every client to identify itself, so requests need SEC_USER_AGENT (for example "Jane Doe jane@example.com").
"""
from __future__ import annotations

import hashlib
import json
import os
import urllib.request
from dataclasses import dataclass
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FILINGS_DIR = ROOT / "data" / "filings"
FINANCEBENCH = "https://raw.githubusercontent.com/patronus-ai/financebench/main/pdfs"


@dataclass(frozen=True)
class Filing:
    doc_id: str
    company: str
    ticker: str
    cik: int
    fiscal_year: int
    fiscal_year_end: str        # "12-31", "06-30"
    filed: date                 # filing date, from the signature page
    sha256: str

    @property
    def path(self) -> Path:
        return FILINGS_DIR / f"{self.doc_id}.pdf"


def _f(doc_id, company, ticker, cik, fy, fye, filed, sha):
    return Filing(doc_id, company, ticker, cik, fy, fye, date.fromisoformat(filed), sha)


FILINGS: list[Filing] = [
    _f("ACTIVISIONBLIZZARD_2019_10K", "Activision Blizzard", "ATVI", 718877, 2019, "12-31", "2020-02-27",
       "017f1bbc1e37f2945a41fa2b5cf39d822e1e9d435a2c2b9c6b1cc76cd114a2df"),
    _f("ACTIVISIONBLIZZARD_2020_10K", "Activision Blizzard", "ATVI", 718877, 2020, "12-31", "2021-02-23",
       "521b66e308144e1a4b261a4f1fba056920e2d88bc3f859ad1290d5b0884842e4"),
    _f("ACTIVISIONBLIZZARD_2021_10K", "Activision Blizzard", "ATVI", 718877, 2021, "12-31", "2022-02-25",
       "8ab642cb348a61cdc81c3eddcf4d7a0dbf0b1461f798e3dd6783eb6727d86a73"),
    _f("ACTIVISIONBLIZZARD_2022_10K", "Activision Blizzard", "ATVI", 718877, 2022, "12-31", "2023-02-23",
       "2f929f118979c52658324f8a78374aba89ce30cf7fc7c3d97dab6177c54f003c"),
    _f("MICROSOFT_2019_10K", "Microsoft", "MSFT", 789019, 2019, "06-30", "2019-08-01",
       "988125b50b8b8ee306a07831f4f46b2042bf9261c8fb7152ae5232251bc43fd9"),
    _f("MICROSOFT_2020_10K", "Microsoft", "MSFT", 789019, 2020, "06-30", "2020-07-30",
       "4e96b8ff8dc97712a167a39db5725a6bb3cab959151e0e5f33831d02c8c12b57"),
    _f("MICROSOFT_2021_10K", "Microsoft", "MSFT", 789019, 2021, "06-30", "2021-07-29",
       "b54bca858992012d6382106f2af667d8a983ced1e2cb48988720396b809b4a2e"),
    _f("MICROSOFT_2022_10K", "Microsoft", "MSFT", 789019, 2022, "06-30", "2022-07-28",
       "561d30b6cfcb5ef2e673d8ae7d5e4264c432e62b972c94233c3569f9f5395212"),
    _f("MICROSOFT_2023_10K", "Microsoft", "MSFT", 789019, 2023, "06-30", "2023-07-27",
       "e534af371c824aab19b8d01f8bc0e9d1e0a3fb418a33119c5224a53d20a0d37b"),
]


def filings(ticker: str | None = None) -> list[Filing]:
    return [f for f in FILINGS if ticker is None or f.ticker == ticker]


def fetch_filing(f: Filing, force: bool = False) -> Path:
    """Download a filing once and check it against its pinned SHA-256."""
    FILINGS_DIR.mkdir(parents=True, exist_ok=True)
    if force or not f.path.exists():
        data = urllib.request.urlopen(f"{FINANCEBENCH}/{f.doc_id}.pdf", timeout=120).read()
        f.path.write_bytes(data)
    digest = hashlib.sha256(f.path.read_bytes()).hexdigest()
    if f.sha256 and digest != f.sha256:
        raise ValueError(f"{f.doc_id}: SHA-256 {digest} does not match the pinned {f.sha256}")
    return f.path


# ---------------------------------------------------------------- SEC EDGAR XBRL company facts
EDGAR_FACTS = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"

# us-gaap tags for the concepts this project cross-checks (first tag found wins)
XBRL_TAGS: dict[str, list[str]] = {
    "revenue": ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet"],
    "operating_income": ["OperatingIncomeLoss"],
    "pretax_income": ["IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
                      "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments"],
    "income_tax": ["IncomeTaxExpenseBenefit"],
    "net_income": ["NetIncomeLoss"],
    "eps_diluted": ["EarningsPerShareDiluted"],
    "total_assets": ["Assets"],
    "total_liabilities": ["Liabilities"],
    "total_equity": ["StockholdersEquity"],
    "cash": ["CashAndCashEquivalentsAtCarryingValue"],
    "cfo": ["NetCashProvidedByUsedInOperatingActivities"],
    "capex": ["PaymentsToAcquirePropertyPlantAndEquipment"],
    "depreciation_amortization": ["DepreciationDepletionAndAmortization", "DepreciationAndAmortization",
                                  "DepreciationAmortizationAndOther"],
    "long_term_debt": ["LongTermDebtNoncurrent"],
}


def filing_value(facts: dict, concept: str, filed: str, period_end: str) -> tuple[float, str] | None:
    """
    The value a given 10-K (identified by its filing date) reported for a concept and fiscal year-end, with the
    tag it used: the like-for-like comparison for a value extracted from that same filing.
    Flows must span about a year; balances must sit at the fiscal year-end (not, say, an opening balance).
    """
    from datetime import date as _d
    gaap = facts.get("facts", {}).get("us-gaap", {})
    end = _d.fromisoformat(period_end)
    for tag in XBRL_TAGS[concept]:
        for rows in gaap.get(tag, {}).get("units", {}).values():
            for r in rows:
                if r.get("form") != "10-K" or r.get("filed") != filed:
                    continue
                if abs((_d.fromisoformat(r["end"]) - end).days) > 7:
                    continue
                if "start" in r and not 350 <= (_d.fromisoformat(r["end"]) - _d.fromisoformat(r["start"])).days <= 380:
                    continue
                return r["val"], tag
    return None


def fetch_company_facts(cik: int, user_agent: str | None = None) -> dict:
    ua = user_agent or os.environ.get("SEC_USER_AGENT")
    if not ua:
        raise RuntimeError("Set SEC_USER_AGENT (for example 'Jane Doe jane@example.com'): the SEC requires it.")
    req = urllib.request.Request(EDGAR_FACTS.format(cik=cik), headers={"User-Agent": ua, "Accept-Encoding": "identity"})
    return json.loads(urllib.request.urlopen(req, timeout=60).read())


def annual_facts(facts: dict, concept: str) -> dict[int, dict]:
    """
    Annual 10-K values for one concept from a company-facts document: {fiscal year: {value, filed, accn, tag}}.

    Duration facts are kept only when they span about a year; when a year was reported in several 10-Ks, the first
    filing is kept (the value as originally reported), which is what an as-of comparison needs.
    """
    from datetime import date as _d
    gaap = facts.get("facts", {}).get("us-gaap", {})
    out: dict[int, dict] = {}
    # filers change tags over time (Revenues before 2018, RevenueFromContractWithCustomer... after ASC 606), so each
    # year is taken from the first tag in the list that reports it
    for tag in XBRL_TAGS[concept]:
        if tag not in gaap:
            continue
        found: dict[int, dict] = {}
        for unit, rows in gaap[tag]["units"].items():
            for r in rows:
                if r.get("form") != "10-K":
                    continue
                if "start" in r:
                    days = (_d.fromisoformat(r["end"]) - _d.fromisoformat(r["start"])).days
                    if not 350 <= days <= 380:
                        continue
                fy = _d.fromisoformat(r["end"]).year
                prev = found.get(fy)
                if prev is None or r["filed"] < prev["filed"]:
                    found[fy] = {"value": r["val"], "filed": r["filed"], "accn": r["accn"], "tag": tag, "unit": unit}
        for fy, x in found.items():
            out.setdefault(fy, x)
    return dict(sorted(out.items()))
