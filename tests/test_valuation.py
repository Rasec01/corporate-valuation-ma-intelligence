import re

import pytest

from cvm.data import external
from cvm.model.forecast import FCST
from cvm.model.valuation import DAMODARAN, PRICE, PROXY, SYNTHETIC_RATINGS, Valuation


def have(name):
    return external.path(name).exists()


@pytest.mark.skipif(not have("damodaran_betas_2022-01.xls"), reason="Damodaran files not downloaded")
def test_damodaran_inputs_match_the_files():
    import pandas as pd
    read = lambda name, sheet: pd.read_excel(external.path(name), sheet, header=None, engine="calamine")
    betas = read("damodaran_betas_2022-01.xls", "Industry Averages")
    row = betas[betas[0] == "Software (Entertainment)"].iloc[0]
    assert row[7] == pytest.approx(DAMODARAN["unlevered_beta"], abs=5e-6)       # corrected for cash
    erp = read("damodaran_implied_erp.xls", "Historical Impl Premiums")
    start_2022 = erp[erp[0] == 2021].iloc[0]                                    # end of 2021 = start of 2022
    assert start_2022[10] == pytest.approx(DAMODARAN["riskfree"]) and start_2022[15] == pytest.approx(DAMODARAN["erp"])
    spreads = read("damodaran_spreads_2022-01.xlsx", "Sheet1")
    table = dict(zip(spreads[0], spreads[1]))
    labels = ["Aaa/AAA", "Aa2/AA", "A1/A+", "A2/A", "A3/A-", "Baa2/BBB", "Ba1/BB+", "Ba2/BB", "B1/B+", "B2/B",
              "B3/B-", "Caa/CCC", "Ca2/CC", "C2/C", "D2/D"]
    assert [round(table[l], 6) for l in labels] == [round(s, 6) for _, _, s in SYNTHETIC_RATINGS]


@pytest.mark.skipif(not have("ATVI_DEFM14A_2022.htm"), reason="merger proxy not downloaded")
def test_benchmark_figures_are_printed_in_the_proxy():
    import html
    raw = external.path("ATVI_DEFM14A_2022.htm").read_text(encoding="utf-8", errors="replace")
    text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", raw)))
    for key in ["dcf_range", "comps_2022_range", "comps_2023_range", "precedents_range"]:
        for v in PROXY[key]:
            assert f"${v:.2f}" in text, (key, v)
    for key in ["mgmt_revenue", "mgmt_ebitda", "mgmt_ufcf"]:
        for v in PROXY[key]:
            assert f"$ {v:,}" in text, (key, v)


def test_cost_of_capital_is_built_from_its_parts():
    v = Valuation()
    assert v.beta == pytest.approx(v.unlevered_beta * (1 + 0.79 * v.debt / (PRICE * 778.888584)))
    assert v.cost_equity == pytest.approx(v.riskfree + v.beta * v.erp)
    assert v.rating == "AAA" and v.coverage > 8.5                      # $3.6bn of debt against $3bn of EBIT
    assert 0.06 < v.wacc < 0.07


def test_dcf_identities_and_sensitivities():
    v = Valuation()
    d = v.dcf()
    assert d["ev"] == pytest.approx(d["pv_fcf"] + d["pv_terminal"])
    assert d["per_share"] == pytest.approx((d["ev"] + v.cash - v.debt) / v.shares_dil)
    grid = v.grid([0.06, 0.07, 0.08], [0.02, 0.025, 0.03])
    assert all(row[0] < row[1] < row[2] for row in grid)                  # higher growth, higher value
    assert all(grid[i][j] > grid[i + 1][j] for i in range(2) for j in range(3))
    assert v.dcf(v.implied_wacc())["per_share"] == pytest.approx(PRICE, abs=0.01)


def test_method_reproduces_allen_and_company():
    """Management's cash flows through this DCF, with Allen & Company's discount and growth ranges, land within
    2% of the range Allen & Company reported. Checks the method; the forecast is separate."""
    lo, hi = Valuation().reproduce_allen()
    alo, ahi = PROXY["dcf_range"]
    assert abs(lo / alo - 1) < 0.02 and abs(hi / ahi - 1) < 0.02


def test_unlevered_cash_flow_treats_share_based_compensation_as_a_cost():
    v = Valuation()
    m = v.model.values
    y = FCST[0]
    nopat = m[("ebit", y)] * (1 - v.tax)                                   # EBIT is after share-based compensation
    assert v.ufcf[y] == pytest.approx(nopat + m[("dep", y)] + m[("amort", y)] - m[("capex", y)]
                                      + sum(m[(f"d_{w}", y)] for w in ["ar", "swdev", "oca", "ap", "defrev", "accrued"]))
    assert v.ebitda[y] == pytest.approx(m[("ebit", y)] + m[("dep", y)] + m[("amort", y)] + m[("sbc", y)]
                                        + m[("c_restr", y)])
