import re

import pytest

from cvm.data.sources import FILINGS
from cvm.model.deal import ATVI_2022, ATVI_2022_DOC, MSFT, NOTE8, Deal
from cvm.data import external

paths = {f.doc_id: f.path for f in FILINGS}


@pytest.mark.skipif(not all(p.exists() for p in paths.values()), reason="run scripts/fetch_filings.py first")
def test_every_filing_figure_is_printed_on_its_cited_page():
    import pymupdf
    cited = [(k, val, doc, page) for k, (val, doc, page) in MSFT.items()]
    cited += [(k, val, ATVI_2022_DOC, page) for k, (val, page) in ATVI_2022.items()]
    missing = []
    for key, val, doc, page in cited:
        text = " ".join(pymupdf.open(paths[doc])[page - 1].get_text().split())
        s = f"{val:,.2f}" if isinstance(val, float) else f"{val:,}"
        if not re.search(rf"(?<![\d,.]){re.escape(s)}(?![\d,])", text):
            missing.append((key, val, doc, page))
    assert not missing


@pytest.mark.skipif(not external.path("MSFT_10K_FY2024.htm").exists(), reason="Microsoft FY2024 10-K not downloaded")
def test_note8_figures_are_printed_in_the_10k():
    import html
    raw = external.path("MSFT_10K_FY2024.htm").read_text(encoding="ascii", errors="replace")
    text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", raw)))
    note = text[text.find("NOTE 8"):text.find("Nuance Communications, Inc. On March")]
    for k, val in NOTE8.items():
        for x in (val if isinstance(val, tuple) else (val,)):
            s = f"{abs(x):,.2f}" if isinstance(x, float) else f"{abs(x):,}"
            assert s in note, (k, x)


def test_allocation_adds_up():
    assert sum(NOTE8[k] for k in ["cash_acquired", "goodwill", "intangibles", "other_assets", "debt", "income_taxes",
                                  "deferred_taxes", "other_liabilities"]) == NOTE8["purchase_price"]
    assert sum(NOTE8[k][0] for k in ["marketing", "technology", "customer"]) == NOTE8["intangibles"]


def test_method_reproduces_microsofts_pro_forma():
    """With Activision's reported earnings in place of the forecast, the pro forma rebuilt from Note 8 lands on the
    $9.55 Microsoft reported: the deal arithmetic is right, and the gap is the earnings forecast."""
    acc = Deal().accretion()
    assert acc["rebuilt_with_actual_earnings"]["eps"] == pytest.approx(NOTE8["pro_forma_fy2023_eps"], abs=0.005)
    assert acc["implied_atvi_net_income"] == pytest.approx(ATVI_2022["net_income"][0], rel=0.01)


def test_accretion_mechanics():
    d = Deal()
    acc = d.accretion()
    a = acc["actual_ppa"]
    assert a["net_income"] == pytest.approx(MSFT["fy2023_net_income"][0] + a["atvi_net_income"]
                                            - a["amortization_after_tax"] - a["forgone_interest_after_tax"])
    assert acc["actual_ppa"]["eps"] < acc["actual_ppa_ex_interest"]["eps"]        # cash had a cost
    assert acc["first_year_amortization"]["actual"] > acc["first_year_amortization"]["announcement"]
    more = Deal(intangible_share=0.35).accretion()["announcement"]["eps"]
    assert more < acc["announcement"]["eps"]                                      # more intangibles, more dilution


def test_premium_and_allocation():
    d = Deal()
    p = d.premium()
    assert p["premium"] == pytest.approx(0.453, abs=0.0005)                      # the announced 45.3%
    al = d.allocation()
    assert al["goodwill"] == pytest.approx(al["price"] - al["identifiable_net_assets"] - 0.79 * al["intangibles"])
    assert abs(al["goodwill"] / NOTE8["goodwill"] - 1) < 0.10
