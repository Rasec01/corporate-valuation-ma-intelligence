"""Activision Blizzard valued as of 14 January 2022: WACC, DCF, multiples, sensitivities, and the merger-proxy benchmark.

Inputs come from Damodaran's January 2022 data (pinned in data/external), the unaffected share price, the step-2
forecast, and the 2021 10-Q. The merger proxy (dated 21 March 2022) is used only to check the result: management's
January 2022 forecasts and Allen & Company's fairness analysis.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..data import external
from .forecast import EST, FCST, Model

# ---------------------------------------------------------------- market and capital-structure inputs
PRICE = 65.39                     # close on 14 January 2022, the last unaffected day
SHARES_OUT = 778.888584           # m, at 26 October 2021 (10-Q cover)
DEAL_PRICE = 95.00
MARGINAL_TAX = 0.21               # US federal rate, for the debt tax shield and re-levering beta

# Damodaran, January 2022 (checked against the files by tests/test_valuation.py)
DAMODARAN = {
    "unlevered_beta": 1.20755,    # Software (Entertainment), unlevered beta corrected for cash, 88 firms
    "riskfree": 0.0151,           # 10-year Treasury at the start of 2022
    "erp": 0.0424,                # implied equity risk premium (FCFE) at the start of 2022
}
# Damodaran's interest-coverage table for large firms: (minimum coverage, rating, January 2022 spread)
SYNTHETIC_RATINGS = [
    (8.5, "AAA", 0.00666), (6.5, "AA", 0.008246), (5.5, "A+", 0.010308), (4.25, "A", 0.01138),
    (3.0, "A-", 0.012864), (2.5, "BBB", 0.015911), (2.25, "BB+", 0.019341), (2.0, "BB", 0.021526),
    (1.75, "B+", 0.031473), (1.5, "B", 0.037767), (1.25, "B-", 0.04616), (0.8, "CCC", 0.077765),
    (0.65, "CC", 0.08196), (0.2, "C", 0.107554), (-1e9, "D", 0.143356),
]

# ---------------------------------------------------------------- benchmark: merger proxy (after the date)
PROXY = {
    "mgmt_revenue": [8625, 10605, 11125, 12237, 12604],          # 2022E-2026E, before deferrals
    "mgmt_ebitda": [3552, 4403, 4973, 5266, 5546],                # adjusted EBITDA (pre-SBC)
    "mgmt_ufcf": [1768, 3387, 3396, 3773, 3886],                  # SBC treated as a cash cost
    "dcf_range": (84.73, 123.87), "dcf_wacc": (0.065, 0.080), "dcf_growth": (0.0225, 0.0275),
    "comps_2022_multiple": (13.5, 18.0), "comps_2022_range": (69.08, 89.05),
    "comps_2023_multiple": (12.5, 15.0), "comps_2023_range": (77.93, 91.67),
    "precedents_range": (72.40, 99.49),
}


@dataclass
class Valuation:
    model: Model = field(default_factory=Model)
    growth: float = 0.025                 # perpetual growth after 2026
    riskfree: float = DAMODARAN["riskfree"]
    erp: float = DAMODARAN["erp"]
    unlevered_beta: float = DAMODARAN["unlevered_beta"]

    def __post_init__(self):
        v, m = self.model.values, self.model
        self.debt = v[("ltd", EST)]
        self.cash = v[("cash", EST)]
        self.shares_dil = m.inputs["shares_dil"]
        self.equity_mv = PRICE * SHARES_OUT
        self.de = self.debt / self.equity_mv
        self.beta = self.unlevered_beta * (1 + (1 - MARGINAL_TAX) * self.de)
        self.cost_equity = self.riskfree + self.beta * self.erp
        interest_expense = self.debt * m.inputs["debt_rate"]
        self.coverage = v[("ebit", EST)] / interest_expense
        self.rating, self.spread = next((r, s) for lo, r, s in SYNTHETIC_RATINGS if self.coverage >= lo)
        self.cost_debt = self.riskfree + self.spread
        w_e = self.equity_mv / (self.equity_mv + self.debt)
        self.weight_equity = w_e
        self.wacc = w_e * self.cost_equity + (1 - w_e) * self.cost_debt * (1 - MARGINAL_TAX)
        self.tax = m.inputs["tax_rate"]
        # unlevered free cash flow; share-based compensation stays in EBIT as a cost (as in Allen & Company's DCF)
        self.ufcf = {}
        for y in FCST:
            wc = sum(v[(f"d_{w}", y)] for w in ["ar", "swdev", "oca", "ap", "defrev", "accrued"])
            self.ufcf[y] = (v[("ebit", y)] * (1 - self.tax) + v[("dep", y)] + v[("amort", y)]
                            - v[("capex", y)] + wc)
        # EBITDA before share-based compensation and restructuring: the basis of management's "adjusted EBITDA"
        # and of the peer multiples in the merger proxy
        self.ebitda = {y: v[("ebit", y)] + v[("dep", y)] + v[("amort", y)] + v[("sbc", y)] + v[("c_restr", y)]
                       for y in [EST] + FCST}

    def dcf(self, wacc: float | None = None, growth: float | None = None, ufcf: list[float] | None = None,
            net_cash: float | None = None) -> dict:
        """Value at 31 December 2021, cash flows at year end, Gordon growth on the 2026 cash flow."""
        w = self.wacc if wacc is None else wacc
        g = self.growth if growth is None else growth
        f = ufcf or [self.ufcf[y] for y in FCST]
        pv = sum(x / (1 + w) ** (t + 1) for t, x in enumerate(f))
        tv = f[-1] * (1 + g) / (w - g)
        pv_tv = tv / (1 + w) ** len(f)
        ev = pv + pv_tv
        nc = self.cash - self.debt if net_cash is None else net_cash
        equity = ev + nc
        return {"pv_fcf": pv, "terminal_value": tv, "pv_terminal": pv_tv, "ev": ev, "net_cash": nc,
                "equity": equity, "per_share": equity / self.shares_dil, "tv_share": pv_tv / ev,
                "exit_multiple": tv / self.ebitda[FCST[-1]]}

    def implied_wacc(self, price: float = PRICE, growth: float | None = None) -> float:
        """The discount rate at which this DCF gives the market price (bisection)."""
        lo, hi = (self.growth if growth is None else growth) + 0.002, 0.30
        for _ in range(100):
            mid = (lo + hi) / 2
            if self.dcf(mid, growth)["per_share"] > price:
                lo = mid
            else:
                hi = mid
        return (lo + hi) / 2

    def grid(self, waccs, growths) -> list[list[float]]:
        return [[self.dcf(w, g)["per_share"] for g in growths] for w in waccs]

    def multiples(self) -> dict:
        """What the market price and the deal price imply, and Allen & Company's peer ranges on our EBITDA."""
        nc = self.cash - self.debt
        out = {}
        for name, price in [("unaffected", PRICE), ("deal", DEAL_PRICE)]:
            ev = price * self.shares_dil - nc
            out[name] = {"price": price, "ev": ev, "ev_ebitda_2022": ev / self.ebitda[2022],
                         "ev_ebitda_2023": ev / self.ebitda[2023],
                         "pe_2022": price / self.model.values[("eps", 2022)]}
        for yr, key in [(2022, "comps_2022_multiple"), (2023, "comps_2023_multiple")]:
            lo, hi = PROXY[key]
            out[f"peer_range_{yr}"] = tuple((m * self.ebitda[yr] + nc) / self.shares_dil for m in (lo, hi))
        return out

    def reproduce_allen(self) -> tuple[float, float]:
        """Management's cash flows through this DCF, with Allen & Company's discount and growth ranges and
        Activision's public net cash at 30 September 2021: a check of the method, not of the forecast."""
        q3 = {f["tag"]: f["value"] / 1e6 for f in _q3_facts() if f["end"] == "2021-09-30" and f["start"] is None}
        nc = q3["CashAndCashEquivalentsAtCarryingValue"] - q3["LongTermDebtNoncurrent"]
        lo = self.dcf(PROXY["dcf_wacc"][1], PROXY["dcf_growth"][0], PROXY["mgmt_ufcf"], nc)["per_share"]
        hi = self.dcf(PROXY["dcf_wacc"][0], PROXY["dcf_growth"][1], PROXY["mgmt_ufcf"], nc)["per_share"]
        return lo, hi


def _q3_facts():
    import json
    return json.loads(external.path("ATVI_10Q_2021Q3_xbrl.json").read_text())["facts"]
