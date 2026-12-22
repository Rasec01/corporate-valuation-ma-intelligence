import re

import pytest

from cvm.data.sources import FILINGS
from cvm.model import history as H
from cvm.model.forecast import COSTS, EST, FCST, HIST, Model

filing = next(f for f in FILINGS if f.doc_id == H.DOC)


@pytest.mark.skipif(not filing.path.exists(), reason="run scripts/fetch_filings.py first")
def test_every_reported_figure_is_printed_on_its_cited_page():
    import pymupdf
    doc = pymupdf.open(filing.path)
    pages = {}
    missing = []
    for name, (values, page) in H.ANNUAL.items():
        text = pages.setdefault(page, " ".join(doc[page - 1].get_text().split()))
        for year, v in values.items():
            if v == 0:
                continue                                   # printed as a dash
            s = f"{abs(v):,.2f}" if isinstance(v, float) and v != int(v) else f"{abs(int(v)):,}"
            pattern = rf"\({re.escape(s)}\)" if v < 0 else rf"(?<![\d,.]){re.escape(s)}(?![\d,])"
            if not re.search(pattern, text):
                missing.append((name, year, v, page))
    assert not missing


def test_reported_lines_add_up():
    c = Model().checks()
    assert c["max_reported_cost_sum_gap"] == 0 and c["max_reported_revenue_build_gap"] == 0
    for y in HIST:
        a = H.ANNUAL
        assert a["revenue"][0][y] - a["total_costs"][0][y] == a["ebit"][0][y]
        assert a["pretax"][0][y] - a["tax"][0][y] == a["net_income"][0][y]
    q = H.NINE_MONTHS
    for i in (0, 1):
        assert sum(q[c][i] for c in COSTS) == q["revenue"][i] - q["ebit"][i]
        assert sum(q[s][i] for s in ["seg_act", "seg_bli", "seg_king", "nonrep", "deferral"]) == q["revenue"][i]


def test_2021_estimate_reproduces_the_company_outlook():
    m = Model()
    c = m.checks()
    assert c["revenue_2021E_vs_outlook"] == pytest.approx(0, abs=1e-9)        # by construction
    assert abs(c["eps_2021E_vs_outlook"]) < 0.10                               # cost lines are an estimate
    q4 = m.values[("revenue", EST)] - H.NINE_MONTHS["revenue"][0]
    assert q4 == pytest.approx(H.OUTLOOK_Q4["revenue"])


def test_three_statements_tie():
    m = Model()
    v = m.values
    assert m.checks()["max_balance_sheet_gap"] < 1e-6
    for y in [EST] + FCST:
        assert v[("cash", y)] - v[("cash", y - 1)] == pytest.approx(v[("net_change", y)])
        d_eq = v[("equity", y)] - v[("equity", y - 1)]
        assert d_eq == pytest.approx(v[("net_income", y)] + v[("sbc", y)] - v[("dividends", y)])


def test_growth_inputs_drive_segment_revenue():
    base, up = Model(), Model(growth={"g_king": [0.18, 0.06, 0.05, 0.04, 0.03]})
    assert up.values[("seg_king", 2022)] == pytest.approx(base.values[("seg_king", 2022)] / 1.08 * 1.18)
    assert up.values[("seg_act", 2026)] == base.values[("seg_act", 2026)]
    assert up.values[("revenue", 2026)] > base.values[("revenue", 2026)]


def test_workbook_formulas_recalculate_to_the_python_model():
    from cvm.model.excel import recalc_check
    r = recalc_check()
    if "skipped" in r:
        pytest.skip(r["skipped"])
    assert r["ok"] and r["compared"] > 400, r
