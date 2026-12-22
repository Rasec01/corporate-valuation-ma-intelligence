"""Three-statement forecast for Activision Blizzard as of 14 January 2022.

Every row is written once, as a formula in a small template language, and the same template is used both to
compute the model here and to write it to Excel with live formulas (cvm.model.excel). Template references:

    {row}         the same year of another row        {row[-1]}   the previous year
    {row@2020}    a fixed year                        {in:name}   an assumption (Inputs sheet)
    {q21:row}     nine months to Sep 2021 (10-Q)       {q20:row}   nine months to Sep 2020 (10-Q)

Years: 2018A-2020A are reported figures (cvm.model.history). 2021E is the nine reported months plus a fourth
quarter sized to the company's own outlook of 2 November 2021: revenue by segment scales the fourth quarter of 2020,
and each cost line keeps its Q4 2020 share of revenue. 2022E-2026E: segment revenue grows at the input rates, each
cost line is the average of its 2020A and 2021E share of revenue (2019 was a restructuring year), working capital
stays at its 2020 year-end share of revenue, and other balance-sheet items are held flat.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import history as H

HIST = [2018, 2019, 2020]
EST = 2021
FCST = [2022, 2023, 2024, 2025, 2026]
YEARS = HIST + [EST] + FCST


@dataclass
class Input:
    name: str
    value: float
    label: str
    basis: str
    fmt: str = "0.0%"


INPUTS = [
    Input("nonrep_pct", 0.07, "Revenue outside the three segments, % of segment revenue",
          "Distribution business and corporate; 7.1%, 7.8%, 6.6% in 2018-2020"),
    Input("tax_rate", 0.16, "Effective tax rate",
          "16.0% in 2020, 15.5% in the nine months to Sep 2021 (2019: 8.0% after discrete items)"),
    Input("debt_rate", 0.030, "Interest rate on long-term debt",
          "$3.6bn of senior notes; cash interest paid $82m in 2020 on $2.7-3.6bn of debt"),
    Input("cash_yield", 0.0025, "Yield on cash", "Near-zero short rates in January 2022", "0.00%"),
    Input("sbc_pct", 0.030, "Share-based compensation, % of revenue",
          "2.7% in 2020; 3.9% in the nine months to Sep 2021 (retention grants)"),
    Input("capex_pct", 0.010, "Capital expenditure, % of revenue", "1.0% in 2020, 1.8% in 2019"),
    Input("dep_pct", 0.45, "Depreciation, % of opening property and equipment", "44% in 2019, 47% in 2020"),
    Input("amort_fcst", 5.0, "Amortization of intangible assets from 2022, $m",
          "$2m in Q3 2021; remaining intangibles are mostly indefinite-lived trademarks", "0"),
    Input("dps", 0.47, "Dividend per share, $", "$0.47 declared in February 2021, held flat", "0.00"),
    Input("shares_basic", 779.0, "Basic shares for dividends, m", "778.9m outstanding at 26 Oct 2021 (10-Q)", "0"),
    Input("shares_dil", 785.0, "Diluted shares, m", "784m in the nine months to Sep 2021", "0"),
    Input("q4_revenue", H.OUTLOOK_Q4["revenue"], "Q4 2021 GAAP revenue outlook, $m", "8-K of 2 Nov 2021", "0"),
    Input("q4_deferral", -H.OUTLOOK_Q4["deferral_change"], "Q4 2021 net effect of revenue deferral, $m",
          "8-K of 2 Nov 2021: $763m of revenue deferred in Q4", "0"),
    Input("q3_amort", H.Q3_2021_AMORT, "Amortization of intangibles in Q3 2021, $m", "10-Q", "0"),
]
INPUT = {i.name: i for i in INPUTS}

# Segment growth, the main judgement in the model: an input row per segment, editable in the workbook.
GROWTH = {
    "g_act": ("Activision growth", [0.00, 0.05, 0.04, 0.03, 0.03],
              "Call of Duty: Vanguard (Nov 2021) and Warzone carry 2022; annual release cadence after"),
    "g_bli": ("Blizzard growth", [0.05, 0.15, 0.05, 0.03, 0.03],
              "Diablo Immortal in 2022; Overwatch 2 and Diablo IV, delayed in Nov 2021, assumed for 2023"),
    "g_king": ("King growth", [0.08, 0.06, 0.05, 0.04, 0.03],
               "Advertising and Candy Crush in-game spending: +12% in 2021E, fading"),
}

COSTS = ["c_product", "c_sra_product", "c_gameops", "c_sra_ingame", "c_pd", "c_sm", "c_ga", "c_restr"]
WC = ["ar", "swdev", "oca", "ap", "defrev", "accrued"]


@dataclass
class Row:
    name: str
    label: str
    section: str
    hist: str | None = None       # template for reported years when not a reported figure
    est: str | None = None        # template for 2021E
    fcst: str | None = None       # template for 2022E-2026E
    fmt: str = "#,##0;(#,##0)"
    bold: bool = False
    years: list[int] = field(default_factory=lambda: YEARS)


def _q4(name: str) -> str:
    """Fourth quarter of 2020: year minus nine months."""
    return f"({{{name}@2020}}-{{q20:{name}}})"


def rows() -> list[Row]:
    R: list[Row] = []
    add = R.append
    pct = "0.0%"
    # ---------------------------------------------------------------- revenue
    add(Row("q4_scale", "Q4 2021 outlook / Q4 2020, before deferrals", "Revenue",
            est="({in:q4_revenue}-{in:q4_deferral})/(" + _q4("seg_act") + "+" + _q4("seg_bli") + "+"
                + _q4("seg_king") + "+" + _q4("nonrep") + ")", fmt="0.000", years=[EST]))
    for key, (label, _, _) in GROWTH.items():
        add(Row(key, label, "Revenue", hist=None, est=None, fcst="INPUT", fmt=pct, years=FCST))
    for seg, g, label in [("seg_act", "g_act", "Activision"), ("seg_bli", "g_bli", "Blizzard"),
                          ("seg_king", "g_king", "King")]:
        add(Row(seg, f"{label} segment revenue", "Revenue",
                est=f"{{q21:{seg}}}+{_q4(seg)}*{{q4_scale}}", fcst=f"{{{seg}[-1]}}*(1+{{{g}}})"))
    add(Row("nonrep", "Other segments and corporate", "Revenue",
            est="{q21:nonrep}+" + _q4("nonrep") + "*{q4_scale}",
            fcst="({seg_act}+{seg_bli}+{seg_king})*{in:nonrep_pct}"))
    add(Row("deferral", "Net effect of revenue deferral", "Revenue",
            est="{q21:deferral}+{in:q4_deferral}", fcst="0"))
    add(Row("revenue", "Total net revenues", "Income statement", hist=None,
            est="{seg_act}+{seg_bli}+{seg_king}+{nonrep}+{deferral}",
            fcst="{seg_act}+{seg_bli}+{seg_king}+{nonrep}+{deferral}", bold=True))
    add(Row("rev_growth", "Revenue growth", "Income statement", hist="{revenue}/{revenue[-1]}-1",
            est="{revenue}/{revenue[-1]}-1", fcst="{revenue}/{revenue[-1]}-1", fmt=pct, years=YEARS[1:]))
    # ---------------------------------------------------------------- costs, as printed
    labels = {"c_product": "Product costs", "c_sra_product": "Software royalties etc. (product sales)",
              "c_gameops": "Game operations and distribution", "c_sra_ingame": "Software royalties etc. (in-game)",
              "c_pd": "Product development", "c_sm": "Sales and marketing", "c_ga": "General and administrative",
              "c_restr": "Restructuring and related"}
    for c in COSTS:
        add(Row(c, labels[c], "Income statement",
                est=f"{{q21:{c}}}+{_q4(c)}/{_q4('revenue')}*{{in:q4_revenue}}",
                fcst=f"{{revenue}}*{{p_{c}}}"))
    add(Row("total_costs", "Total costs and expenses", "Income statement",
            est="+".join(f"{{{c}}}" for c in COSTS), fcst="+".join(f"{{{c}}}" for c in COSTS), bold=True))
    add(Row("ebit", "Operating income", "Income statement", est="{revenue}-{total_costs}",
            fcst="{revenue}-{total_costs}", bold=True))
    add(Row("ebit_margin", "Operating margin", "Income statement", hist="{ebit}/{revenue}",
            est="{ebit}/{revenue}", fcst="{ebit}/{revenue}", fmt=pct))
    add(Row("interest", "Interest and other expense (income)", "Income statement",
            est="{q21:interest}+" + _q4("interest"),
            fcst="{ltd[-1]}*{in:debt_rate}-{cash[-1]}*{in:cash_yield}"))
    add(Row("loss_debt", "Loss on extinguishment of debt", "Income statement", est="0", fcst="0"))
    add(Row("pretax", "Income before tax", "Income statement", est="{ebit}-{interest}-{loss_debt}",
            fcst="{ebit}-{interest}-{loss_debt}"))
    add(Row("tax", "Income tax expense", "Income statement",
            est="{q21:tax}+({pretax}-{q21:pretax})*{q21:tax}/{q21:pretax}", fcst="{pretax}*{in:tax_rate}"))
    add(Row("net_income", "Net income", "Income statement", est="{pretax}-{tax}", fcst="{pretax}-{tax}",
            bold=True))
    add(Row("shares_dil", "Diluted shares (m)", "Income statement", est="{q21:shares_dil}",
            fcst="{in:shares_dil}"))
    add(Row("eps", "Diluted EPS ($)", "Income statement", est="{net_income}/{shares_dil}",
            fcst="{net_income}/{shares_dil}", fmt="0.00", bold=True))
    # ---------------------------------------------------------------- ratios driving the forecast
    for c in COSTS:
        add(Row(f"p_{c}", f"{labels[c]}, % of revenue", "Ratios", hist=f"{{{c}}}/{{revenue}}",
                est=f"{{{c}}}/{{revenue}}", fcst=f"({{p_{c}@2020}}+{{p_{c}@2021}})/2", fmt=pct))
    wl = {"ar": "Accounts receivable", "swdev": "Software development", "oca": "Other current assets",
          "ap": "Accounts payable", "defrev": "Deferred revenues", "accrued": "Accrued expenses and other"}
    for w in WC:
        add(Row(f"p_{w}", f"{wl[w]}, % of revenue", "Ratios", hist=f"{{{w}}}/{{revenue}}",
                est=f"{{p_{w}@2020}}", fcst=f"{{p_{w}@2020}}", fmt=pct,
                years=[2019, 2020, EST] + FCST))
    # ---------------------------------------------------------------- cash flow
    add(Row("dep", "Depreciation", "Cash flow", hist="{dep_amort}-{amort}",
            est="({q21:dep_amort}-{q21:amort})+(" + _q4("dep_amort") + "-" + _q4("amort") + ")",
            fcst="{ppe[-1]}*{in:dep_pct}"))
    add(Row("amort", "Amortization of intangible assets", "Cash flow", est="{q21:amort}+{in:q3_amort}",
            fcst="MIN({in:amort_fcst},{intangibles[-1]})"))
    add(Row("sbc", "Share-based compensation", "Cash flow", est="{q21:sbc}+" + _q4("sbc"),
            fcst="{revenue}*{in:sbc_pct}"))
    for w, sign in [("ar", "-"), ("swdev", "-"), ("oca", "-"), ("ap", "+"), ("defrev", "+"), ("accrued", "+")]:
        add(Row(f"d_{w}", f"Change in {wl[w].lower()}", "Cash flow",
                est=f"{sign}({{{w}}}-{{{w}[-1]}})", fcst=f"{sign}({{{w}}}-{{{w}[-1]}})", years=[EST] + FCST))
    add(Row("cfo", "Cash from operations", "Cash flow",
            est="{net_income}+{dep}+{amort}+{sbc}+" + "+".join(f"{{d_{w}}}" for w in WC),
            fcst="{net_income}+{dep}+{amort}+{sbc}+" + "+".join(f"{{d_{w}}}" for w in WC), bold=True,
            years=[EST] + FCST))
    add(Row("capex", "Capital expenditure", "Cash flow", est="{q21:capex}+" + _q4("capex"),
            fcst="{revenue}*{in:capex_pct}"))
    add(Row("fcf", "Free cash flow", "Cash flow", est="{cfo}-{capex}", fcst="{cfo}-{capex}", bold=True,
            years=[EST] + FCST))
    add(Row("dividends", "Dividends", "Cash flow", est="{in:dps}*{in:shares_basic}",
            fcst="{in:dps}*{in:shares_basic}"))
    add(Row("net_change", "Change in cash", "Cash flow", est="{fcf}-{dividends}", fcst="{fcf}-{dividends}",
            years=[EST] + FCST))
    # ---------------------------------------------------------------- balance sheet
    BS = [EST] + FCST
    bsy = [2019, 2020] + BS
    add(Row("cash", "Cash and cash equivalents", "Balance sheet", est="{cash[-1]}+{net_change}",
            fcst="{cash[-1]}+{net_change}", years=bsy))
    for w in ["ar", "oca"]:
        add(Row(w, wl[w], "Balance sheet", est=f"{{revenue}}*{{p_{w}}}", fcst=f"{{revenue}}*{{p_{w}}}", years=bsy))
    add(Row("swdev", "Software development (current and non-current)", "Balance sheet",
            hist="{swdev_cur}+{swdev_nc}", est="{revenue}*{p_swdev}", fcst="{revenue}*{p_swdev}", years=bsy))
    add(Row("ppe", "Property and equipment", "Balance sheet", est="{ppe[-1]}+{capex}-{dep}",
            fcst="{ppe[-1]}+{capex}-{dep}", years=bsy))
    for n, l in [("dta", "Deferred income taxes"), ("other_assets", "Other assets")]:
        add(Row(n, l, "Balance sheet", est=f"{{{n}[-1]}}", fcst=f"{{{n}[-1]}}", years=bsy))
    add(Row("intangibles", "Intangible assets", "Balance sheet", est="{intangibles[-1]}-{amort}",
            fcst="{intangibles[-1]}-{amort}", years=bsy))
    add(Row("goodwill", "Goodwill", "Balance sheet", est="{goodwill[-1]}", fcst="{goodwill[-1]}", years=bsy))
    assets = "{cash}+{ar}+{swdev}+{oca}+{ppe}+{dta}+{other_assets}+{intangibles}+{goodwill}"
    add(Row("total_assets", "Total assets", "Balance sheet", est=assets, fcst=assets, bold=True, years=bsy))
    for w in ["ap", "defrev", "accrued"]:
        add(Row(w, wl[w], "Balance sheet", est=f"{{revenue}}*{{p_{w}}}", fcst=f"{{revenue}}*{{p_{w}}}", years=bsy))
    for n, l in [("ltd", "Long-term debt"), ("dtl", "Deferred income taxes (liability)"),
                 ("other_liab", "Other liabilities")]:
        add(Row(n, l, "Balance sheet", est=f"{{{n}[-1]}}", fcst=f"{{{n}[-1]}}", years=bsy))
    liab = "{ap}+{defrev}+{accrued}+{ltd}+{dtl}+{other_liab}"
    add(Row("total_liab", "Total liabilities", "Balance sheet", est=liab, fcst=liab, bold=True, years=bsy))
    eq = "{equity[-1]}+{net_income}+{sbc}-{dividends}"
    add(Row("equity", "Shareholders' equity", "Balance sheet", est=eq, fcst=eq, bold=True, years=bsy))
    add(Row("bs_check", "Assets - liabilities - equity", "Balance sheet",
            hist="{total_assets}-{total_liab}-{equity}", est="{total_assets}-{total_liab}-{equity}",
            fcst="{total_assets}-{total_liab}-{equity}", years=bsy, fmt="0.0;-0.0;0"))
    return R


def reported(name: str, year: int) -> float | None:
    if name in H.ANNUAL:
        return H.ANNUAL[name][0].get(year)
    return None


HIDDEN_HISTORY = ["swdev_cur", "swdev_nc", "dep_amort"]   # reported lines used only through other rows

TOKEN = re.compile(r"\{([a-z0-9_:]+)(?:\[(-1)\]|@(\d{4}))?\}")


def template(row: Row, year: int) -> str | None:
    if year not in row.years:
        return None
    if year in HIST:
        return row.hist           # None: a reported figure
    return row.est if year == EST else row.fcst


class Model:
    """Evaluates the rows for every year; `values[(name, year)]`."""

    def __init__(self, growth: dict[str, list[float]] | None = None, inputs: dict[str, float] | None = None):
        self.rows = rows()
        self.by_name = {r.name: r for r in self.rows}
        self.growth = {k: list(v[1]) for k, v in GROWTH.items()}
        self.growth.update(growth or {})
        self.inputs = {i.name: i.value for i in INPUTS}
        self.inputs.update(inputs or {})
        self.values: dict[tuple[str, int], float] = {}
        for r in self.rows:
            for y in r.years:
                self.get(r.name, y)

    def get(self, name: str, year: int) -> float:
        key = (name, year)
        if key in self.values:
            return self.values[key]
        row = self.by_name.get(name)
        if name in self.growth and year in FCST:
            v = self.growth[name][FCST.index(year)]
        elif row is None or year in HIST and row.hist is None:
            v = reported(name, year)
            if v is None:
                raise KeyError(f"no value for {name} {year}")
        else:
            t = template(row, year)
            if t is None:
                raise KeyError(f"{name} has no {year}")
            v = self._eval(t, year)
        self.values[key] = v
        return v

    def _eval(self, t: str, year: int) -> float:
        def sub(m):
            ref, prev, fixed = m.group(1), m.group(2), m.group(3)
            if ref.startswith("in:"):
                return repr(float(self.inputs[ref[3:]]))
            if ref.startswith("q21:") or ref.startswith("q20:"):
                return repr(float(H.NINE_MONTHS[ref[4:]][0 if ref.startswith("q21") else 1]))
            y = int(fixed) if fixed else year - 1 if prev else year
            return repr(float(self.get(ref, y)))
        expr = TOKEN.sub(sub, t).replace("MIN(", "min(")
        return float(eval(expr, {"__builtins__": {}}, {"min": min}))

    def table(self):
        import pandas as pd
        data = {r.label: [self.values.get((r.name, y)) for y in YEARS] for r in self.rows}
        return pd.DataFrame(data, index=[f"{y}{'A' if y in HIST else 'E'}" for y in YEARS]).T

    def checks(self) -> dict[str, float]:
        v = self.values
        return {
            "revenue_2021E_vs_outlook": v[("revenue", EST)] - H.OUTLOOK_Q4["revenue_fy"],
            "eps_2021E_vs_outlook": v[("eps", EST)] - H.OUTLOOK_Q4["eps_fy"],
            "max_balance_sheet_gap": max(abs(v[("bs_check", y)]) for y in [2019, 2020, EST] + FCST),
            "max_reported_cost_sum_gap": max(
                abs(sum(reported(c, y) for c in COSTS) - reported("total_costs", y)) for y in HIST),
            "max_reported_revenue_build_gap": max(
                abs(sum(reported(s, y) for s in ["seg_act", "seg_bli", "seg_king", "nonrep", "deferral"])
                    - reported("revenue", y)) for y in HIST),
        }
