from datetime import date

import pytest

from cvm.data import panel
from cvm.data.panel import Observation
from cvm.data.sources import FILINGS, annual_facts


def obs(concept, fy, value, doc, filed, ticker="ATVI"):
    return Observation(ticker, concept, fy, value, doc, date.fromisoformat(filed), 1, "p1-l1", str(value), concept)


# ---------------------------------------------------------------- registry
def test_registry_is_complete_and_dated():
    assert len(FILINGS) == 9 and len({f.sha256 for f in FILINGS}) == 9
    assert all(len(f.sha256) == 64 for f in FILINGS)
    for f in FILINGS:
        fye = date.fromisoformat(f"{f.fiscal_year}-{f.fiscal_year_end}")
        assert 0 < (f.filed - fye).days < 120, f.doc_id          # 10-Ks are filed within about two months
    atvi_2021 = next(f for f in FILINGS if f.doc_id == "ACTIVISIONBLIZZARD_2021_10K")
    assert atvi_2021.filed > date(2022, 1, 18)                      # after the deal was announced


# ---------------------------------------------------------------- panel views
PANEL = [
    obs("revenue", 2019, 6489e6, "A2019", "2020-02-27"),
    obs("revenue", 2019, 6489e6, "A2020", "2021-02-23"),
    obs("revenue", 2020, 8086e6, "A2020", "2021-02-23"),
    obs("revenue", 2020, 8100e6, "A2021", "2022-02-25"),       # restated in the next filing
    obs("revenue", 2021, 8803e6, "A2021", "2022-02-25"),
]


def test_as_of_uses_only_filings_published_by_then():
    view = panel.as_of(PANEL, date(2022, 1, 14))
    assert ("ATVI", "revenue", 2021) not in view
    assert view[("ATVI", "revenue", 2020)].value == 8086e6 and view[("ATVI", "revenue", 2020)].doc_id == "A2020"


def test_latest_takes_the_restated_value():
    assert panel.latest(PANEL)[("ATVI", "revenue", 2020)].value == 8100e6


def test_restatements_and_consistency():
    r = panel.restatements(PANEL)
    assert len(r) == 1 and r[0]["fiscal_year"] == 2020 and [v[0] for v in r[0]["versions"]] == ["A2020", "A2021"]
    c = panel.consistency(PANEL)
    assert c == {"company_years": 3, "reported_more_than_once": 2, "identical": 1, "differ": 1}


def test_rounding_is_not_a_restatement():
    p = [obs("eps_diluted", 2020, 2.82, "A", "2021-02-23"), obs("eps_diluted", 2020, 2.821, "B", "2022-02-25")]
    assert panel.restatements(p) == []


def test_store_as_of_sql(tmp_path):
    from cvm.data import store
    path = store.write(PANEL, [], tmp_path / "p.duckdb")
    con = store.connect(path)
    rows = con.execute(f"SELECT fiscal_year, value FROM ({store.as_of_sql('2022-01-14')}) ORDER BY 1").fetchall()
    assert rows == [(2019, 6489e6), (2020, 8086e6)]
    assert con.execute("SELECT value FROM latest WHERE fiscal_year = 2020").fetchone()[0] == 8100e6


# ---------------------------------------------------------------- SEC XBRL company facts
FACTS = {"facts": {"us-gaap": {"Revenues": {"units": {"USD": [
    {"start": "2020-01-01", "end": "2020-12-31", "val": 8086000000, "form": "10-K", "filed": "2021-02-23", "accn": "a"},
    {"start": "2020-01-01", "end": "2020-12-31", "val": 8086000000, "form": "10-K", "filed": "2022-02-25", "accn": "b"},
    {"start": "2020-10-01", "end": "2020-12-31", "val": 2412000000, "form": "10-K", "filed": "2021-02-23", "accn": "a"},
    {"start": "2021-01-01", "end": "2021-09-30", "val": 6000000000, "form": "10-Q", "filed": "2021-11-02", "accn": "q"},
]}}}}}


def test_xbrl_years_come_from_whichever_tag_reports_them():
    f = {"facts": {"us-gaap": {
        "Revenues": {"units": {"USD": [
            {"start": "2017-01-01", "end": "2017-12-31", "val": 7017, "form": "10-K", "filed": "2018-02-27", "accn": "x"}]}},
        "RevenueFromContractWithCustomerExcludingAssessedTax": {"units": {"USD": [
            {"start": "2017-01-01", "end": "2017-12-31", "val": 7017, "form": "10-K", "filed": "2019-02-28", "accn": "y"},
            {"start": "2020-01-01", "end": "2020-12-31", "val": 8086, "form": "10-K", "filed": "2021-02-23", "accn": "z"}]}}}}}
    got = annual_facts(f, "revenue")
    assert list(got) == [2017, 2020] and got[2017]["tag"] == "Revenues" and got[2020]["value"] == 8086


def test_xbrl_annual_facts_keep_full_years_from_10ks_as_first_reported():
    got = annual_facts(FACTS, "revenue")
    assert list(got) == [2020] and got[2020]["value"] == 8086000000 and got[2020]["accn"] == "a"


# ---------------------------------------------------------------- the real filings
filings_present = all(f.path.exists() for f in FILINGS)


@pytest.mark.skipif(not filings_present, reason="run scripts/fetch_filings.py first")
def test_real_panel_is_consistent_and_cited():
    obs_, checks = panel.build(FILINGS)
    assert not [c for c in checks if c.status == "fail"]
    c = panel.consistency(obs_)
    assert c["reported_more_than_once"] > 250 and c["differ"] == 0
    latest = panel.latest(obs_)
    rev = latest[("ATVI", "revenue", 2021)]
    assert rev.value == 8803e6 and rev.doc_id == "ACTIVISIONBLIZZARD_2022_10K" and rev.quote.replace(",", "").endswith("8803")
    assert latest[("MSFT", "revenue", 2022)].value == 198270e6
    assert ("ATVI", "revenue", 2021) not in panel.as_of(obs_, date(2022, 1, 14))


def test_filing_value_matches_the_same_filing_and_fiscal_year_end():
    from cvm.data.sources import filing_value
    f = {"facts": {"us-gaap": {"StockholdersEquity": {"units": {"USD": [
        {"end": "2018-01-01", "val": 9553, "form": "10-K", "filed": "2019-02-28", "accn": "a"},   # opening balance
        {"end": "2018-12-31", "val": 11392, "form": "10-K", "filed": "2019-02-28", "accn": "a"},
        {"end": "2018-12-31", "val": 11000, "form": "10-K", "filed": "2020-02-27", "accn": "b"}]}}}}}
    assert filing_value(f, "total_equity", "2019-02-28", "2018-12-31") == (11392, "StockholdersEquity")
    assert filing_value(f, "total_equity", "2021-02-23", "2018-12-31") is None


def test_trailing_twelve_months_to_q3_2021():
    from cvm.data import interim
    doc = interim.load()
    assert doc["source"]["filed"] == "2021-11-02" < "2022-01-14"            # public before the valuation date
    t = interim.ttm(doc, {"revenue": 8086e6, "operating_income": 2734e6, "net_income": 2197e6})
    assert t["revenue"]["value"] == 8086e6 + 6640e6 - 5674e6 == 9052e6
    assert t["operating_income"]["value"] == 3173e6 and t["net_income"]["value"] == 2644e6
    assert t["cash"]["value"] == 9718e6 and t["long_term_debt"]["value"] == 3607e6


def test_external_inputs_are_pinned_and_the_committed_ones_are_present():
    from cvm.data import external
    assert all(len(e.sha256) == 64 for e in external.EXTERNAL)
    status = dict(external.check())
    assert all(status[e.name] == "ok" for e in external.EXTERNAL if e.committed)
    assert external.unaffected_price()["close"] == 65.39 and round(95 / 65.39 - 1, 3) == 0.453
