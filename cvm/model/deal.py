"""The deal from Microsoft's side: premium, financing, earnings accretion or dilution, and purchase-price allocation.

Two views. The announcement view uses what was public on 14 January 2022 plus stated assumptions (how much of the
price becomes amortizable intangibles, and over how long). The outcome view replaces those assumptions with what
Microsoft reported in Note 8 of its FY2024 10-K, and the comparison with Microsoft's own pro forma earnings shows
which part of the gap comes from the deal arithmetic and which from the Activision forecast.

Every Microsoft figure is cited to a page of a 10-K; tests/test_deal.py finds each one there.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .forecast import Model
from .valuation import DEAL_PRICE, PRICE, Valuation

# (value $m unless stated, document, PDF page)
MSFT = {
    "fy2021_cash_investments":       (130334, "MICROSOFT_2021_10K", 59),   # cash, equivalents, short-term investments
    "fy2020_cash_investments":       (136527, "MICROSOFT_2021_10K", 59),
    "fy2021_interest_income":        (2131, "MICROSOFT_2021_10K", 70),     # interest and dividends income
    "fy2023_net_income":             (72361, "MICROSOFT_2023_10K", 58),
    "fy2023_pretax":                 (89311, "MICROSOFT_2023_10K", 58),
    "fy2023_tax":                    (16950, "MICROSOFT_2023_10K", 58),
    "fy2023_diluted_shares":         (7472, "MICROSOFT_2023_10K", 58),
    "fy2023_eps":                    (9.68, "MICROSOFT_2023_10K", 58),
    "fy2023_cash_investments":       (111262, "MICROSOFT_2023_10K", 60),
    "fy2022_cash_investments":       (104757, "MICROSOFT_2023_10K", 60),
    "fy2023_interest_income":        (2994, "MICROSOFT_2023_10K", 71),
}
# Note 8 of the FY2024 10-K (data/external/MSFT_10K_FY2024.htm): the outcome
NOTE8 = {
    "purchase_price": 75408, "cash_acquired": 12976, "goodwill": 50969, "intangibles": 21969,
    "other_assets": 2501, "debt": -2799, "income_taxes": -1914, "deferred_taxes": -4677, "other_liabilities": -3617,
    "marketing": (11619, 24), "technology": (9689, 4), "customer": (661, 4),         # ($m, weighted life in years)
    "pro_forma_fy2023_net_income": 71383, "pro_forma_fy2023_eps": 9.55,
    "fy2024_revenue_contribution": 5729, "fy2024_operating_loss": -1362,
}
# Activision's 2022 as reported in its 2022 10-K (filed 23 February 2023): the forecast's outcome
ATVI_2022 = {"revenue": (7528, 68), "operating_income": (1670, 68), "net_income": (1513, 68)}
ATVI_2022_DOC = "ACTIVISIONBLIZZARD_2022_10K"
VWAP_PREMIUM = 0.503          # premium to the 30-day volume-weighted price (merger proxy, for reference)


def v(key):
    return MSFT[key][0]


@dataclass
class Deal:
    model: Model = field(default_factory=Model)
    # announcement-view assumptions: how much of the price becomes amortizable intangibles, and over how long
    intangible_share: float = 0.25
    intangible_life: float = 10.0

    def __post_init__(self):
        self.val = Valuation(self.model)
        self.shares = self.val.shares_dil
        self.equity_value = DEAL_PRICE * self.shares
        self.net_cash = self.val.cash - self.val.debt
        self.ev = self.equity_value - self.net_cash
        self.tax = v("fy2023_tax") / v("fy2023_pretax")
        self.yield_2021 = v("fy2021_interest_income") / ((v("fy2021_cash_investments") + v("fy2020_cash_investments")) / 2)
        self.yield_2023 = v("fy2023_interest_income") / ((v("fy2023_cash_investments") + v("fy2022_cash_investments")) / 2)
        m = self.model.values
        # Microsoft's FY2023 runs July 2022 - June 2023: half of each Activision calendar year
        self.atvi_ni_fy2023 = (m[("net_income", 2022)] + m[("net_income", 2023)]) / 2
        self.atvi_amort_fy2023 = (m[("amort", 2022)] + m[("amort", 2023)]) / 2

    # ---------------------------------------------------------------- price
    def premium(self) -> dict:
        d = self.val.dcf()
        return {
            "premium": DEAL_PRICE / PRICE - 1, "premium_paid": (DEAL_PRICE - PRICE) * self.shares,
            "equity_value": self.equity_value, "enterprise_value": self.ev,
            "vwap_30d": DEAL_PRICE / (1 + VWAP_PREMIUM),
            "dcf_per_share": d["per_share"], "price_vs_dcf": DEAL_PRICE / d["per_share"] - 1,
            # value the buyer must create beyond the standalone DCF for the price to pay off
            "synergies_needed_vs_dcf": max(0.0, (DEAL_PRICE - d["per_share"]) * self.shares),
            "synergies_needed_vs_market": (DEAL_PRICE - PRICE) * self.shares,
        }

    # ---------------------------------------------------------------- financing
    def financing(self) -> dict:
        cash = v("fy2021_cash_investments")
        return {"cash_and_investments_jun2021": cash, "equity_value": self.equity_value,
                "share_of_cash": self.equity_value / cash, "remaining": cash - self.equity_value,
                "after_tax_cost_of_cash": self.yield_2021 * (1 - self.tax)}

    # ---------------------------------------------------------------- earnings
    def _pro_forma(self, amortization: float, price: float, yield_: float, forgone_interest: bool,
                   atvi_ni: float | None = None) -> dict:
        base_ni, shares, base_eps = v("fy2023_net_income"), v("fy2023_diluted_shares"), v("fy2023_eps")
        t = self.tax
        atvi_ni = self.atvi_ni_fy2023 if atvi_ni is None else atvi_ni
        new_amort = (amortization - self.atvi_amort_fy2023) * (1 - t)
        interest = price * yield_ * (1 - t) if forgone_interest else 0.0
        ni = base_ni + atvi_ni - new_amort - interest
        eps = ni / shares
        return {"net_income": ni, "eps": eps, "accretion": eps / base_eps - 1, "atvi_net_income": atvi_ni,
                "amortization_after_tax": new_amort, "forgone_interest_after_tax": interest}

    def accretion(self) -> dict:
        """Microsoft FY2023 (to June 2023) as if Activision had been owned from 1 July 2022. Microsoft's reported
        FY2023 is the standalone base in every column, so the columns differ only in the deal."""
        ann_amort = self.intangible_share * self.equity_value / self.intangible_life
        act_amort = sum(a / life for a, life in (NOTE8["marketing"], NOTE8["technology"], NOTE8["customer"]))
        out = {
            "announcement": self._pro_forma(ann_amort, self.equity_value, self.yield_2021, True),
            "announcement_ex_interest": self._pro_forma(ann_amort, self.equity_value, self.yield_2021, False),
            "actual_ppa": self._pro_forma(act_amort, NOTE8["purchase_price"], self.yield_2023, True),
            "actual_ppa_ex_interest": self._pro_forma(act_amort, NOTE8["purchase_price"], self.yield_2023, False),
            # method check: Activision's reported 2022 earnings in place of the forecast, no forgone interest
            # (Microsoft's pro forma adjusts for purchase accounting, "primarily amortization of intangible assets")
            "rebuilt_with_actual_earnings": self._pro_forma(act_amort, NOTE8["purchase_price"], self.yield_2023, False,
                                                            ATVI_2022["net_income"][0]),
        }
        reported_ni = NOTE8["pro_forma_fy2023_net_income"]
        out["microsoft_reported"] = {"net_income": reported_ni, "eps": NOTE8["pro_forma_fy2023_eps"],
                                     "accretion": NOTE8["pro_forma_fy2023_eps"] / v("fy2023_eps") - 1}
        # what Microsoft's pro forma implies Activision earned before the new amortization
        out["implied_atvi_net_income"] = (reported_ni - v("fy2023_net_income")
                                          + out["actual_ppa_ex_interest"]["amortization_after_tax"])
        out["first_year_amortization"] = {"announcement": ann_amort, "actual": act_amort}
        return out

    # ---------------------------------------------------------------- purchase-price allocation
    def allocation(self, price: float | None = None) -> dict:
        """Goodwill estimated from the forecast balance sheet at end 2023 (closing was 13 October 2023): the
        price less identifiable net assets (book equity without the old goodwill and intangibles), less new
        intangibles, plus the deferred tax liability they create at the 21% rate."""
        price = NOTE8["purchase_price"] if price is None else price
        m = self.model.values
        identifiable = m[("equity", 2023)] - m[("goodwill", 2023)] - m[("intangibles", 2023)]
        intangibles = self.intangible_share * price
        dtl = 0.21 * intangibles
        goodwill = price - identifiable - intangibles + dtl
        return {"price": price, "identifiable_net_assets": identifiable, "intangibles": intangibles,
                "deferred_tax_on_intangibles": dtl, "goodwill": goodwill,
                "actual_goodwill": NOTE8["goodwill"], "actual_intangibles": NOTE8["intangibles"],
                "actual_intangible_share": NOTE8["intangibles"] / NOTE8["purchase_price"]}

    # ---------------------------------------------------------------- forecast against outcome
    def forecast_outcome(self) -> dict:
        m = self.model.values
        key = {"revenue": "revenue", "operating_income": "ebit", "net_income": "net_income"}
        return {k: {"forecast": m[(key[k], 2022)], "actual": a, "error": m[(key[k], 2022)] / a - 1}
                for k, (a, _) in ATVI_2022.items()}
