"""Write the forecast to Excel with live formulas.

Each cell is rendered from the same template that cvm.model.forecast evaluates, so the workbook and the Python
model cannot drift apart; `recalc_check` recalculates the file in LibreOffice and compares every cell.
Reported figures are blue with a comment naming the filing and page; assumptions are blue on yellow.
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

import xlsxwriter
from xlsxwriter.utility import xl_col_to_name, xl_rowcol_to_cell

from . import history as H
from .forecast import EST, FCST, GROWTH, HIDDEN_HISTORY, HIST, INPUTS, TOKEN, YEARS, Model, template

FIRST_COL = 2                                   # column C holds the first year
COL = {y: FIRST_COL + i for i, y in enumerate(YEARS)}


def _layout(model: Model):
    """Excel row (0-based) for every model row, with section headers and the hidden helper rows."""
    pos, out, r = {}, [], 3
    section = None
    for row in model.rows:
        if row.section != section:
            section = row.section
            out.append(("header", section, r))
            r += 1
        pos[row.name] = r
        out.append(("row", row, r))
        r += 1
    out.append(("header", "Reported lines used by other rows", r))
    r += 1
    for name in HIDDEN_HISTORY:
        pos[name] = r
        out.append(("hidden", name, r))
        r += 1
    return pos, out


def write(path: str | Path, model: Model | None = None, cached: bool = True) -> Path:
    """cached=False leaves formula results empty, so a recalculation check cannot pass on stored values."""
    model = model or Model()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb = xlsxwriter.Workbook(str(path))
    f = {
        "title": wb.add_format({"bold": True, "font_size": 14}),
        "head": wb.add_format({"bold": True, "bottom": 1, "align": "right"}),
        "sec": wb.add_format({"bold": True, "font_color": "#1F3864", "top": 1}),
        "note": wb.add_format({"italic": True, "font_color": "#595959"}),
        "key": wb.add_format({"font_color": "#A6A6A6", "font_size": 8}),
    }
    cache = {}

    def fmt(num, kind="calc", bold=False):
        k = (num, kind, bold)
        if k not in cache:
            spec = {"num_format": num, "bold": bold}
            if kind == "reported":
                spec["font_color"] = "#0000FF"
            if kind == "input":
                spec.update(font_color="#0000FF", bg_color="#FFF2CC")
            cache[k] = wb.add_format(spec)
        return cache[k]

    # ---------------------------------------------------------------- Inputs
    ws_in = wb.add_worksheet("Inputs")
    ws_in.set_column(0, 0, 52); ws_in.set_column(1, 1, 12); ws_in.set_column(2, 2, 95)
    ws_in.write(0, 0, "Assumptions (blue on yellow: change these)", f["title"])
    ws_in.write_row(2, 0, ["Assumption", "Value", "Basis"], f["head"])
    for i, inp in enumerate(INPUTS):
        r = 3 + i
        ws_in.write(r, 0, inp.label)
        ws_in.write_number(r, 1, model.inputs[inp.name], fmt(inp.fmt, "input"))
        ws_in.write(r, 2, inp.basis, f["note"])
        wb.define_name(f"in_{inp.name}", f"=Inputs!$B${r + 1}")
    r = 4 + len(INPUTS)
    ws_in.write(r, 0, "Segment growth is set year by year on the Model sheet (rows on yellow).", f["note"])
    for key, (label, _, basis) in GROWTH.items():
        r += 1
        ws_in.write(r, 0, label); ws_in.write(r, 2, basis, f["note"])

    # ---------------------------------------------------------------- Interim
    ws_q = wb.add_worksheet("Interim")
    ws_q.set_column(0, 0, 30); ws_q.set_column(1, 2, 14)
    ws_q.write(0, 0, "Nine months to 30 September ($m)", f["title"])
    ws_q.write(1, 0, H.Q3_10Q, f["note"])
    ws_q.write_row(2, 0, ["Line", "2021", "2020"], f["head"])
    qpos = {}
    labels = {r.name: r.label for r in model.rows}
    labels.update(dep_amort="Depreciation and amortization")
    ws_q.set_column(0, 0, 46)
    for i, (name, (a, b)) in enumerate(H.NINE_MONTHS.items()):
        r = 3 + i
        qpos[name] = r
        ws_q.write(r, 0, labels.get(name, name))
        ws_q.write_number(r, 1, a, fmt("#,##0;(#,##0)", "reported"))
        ws_q.write_number(r, 2, b, fmt("#,##0;(#,##0)", "reported"))

    # ---------------------------------------------------------------- Model
    ws = wb.add_worksheet("Model")
    ws.set_column(0, 0, 46); ws.set_column(1, 1, 14, f["key"]); ws.set_column(FIRST_COL, FIRST_COL + len(YEARS), 11)
    ws.freeze_panes(3, FIRST_COL)
    ws.write(0, 0, "Activision Blizzard: forecast as of 14 January 2022 ($m)", f["title"])
    ws.write(1, 0, "Blue: reported (hover for the source). Blue on yellow: assumption. Black: formula.", f["note"])
    ws.write(2, 0, "", f["head"]); ws.write(2, 1, "key", f["head"])
    for y in YEARS:
        ws.write(2, COL[y], f"{y}{'A' if y in HIST else 'E'}", f["head"])
    pos, layout = _layout(model)

    def render(t: str, year: int) -> str:
        def sub(m):
            ref, prev, fixed = m.group(1), m.group(2), m.group(3)
            if ref.startswith("in:"):
                return f"in_{ref[3:]}"
            if ref[:4] in ("q21:", "q20:"):
                return f"Interim!${'B' if ref.startswith('q21') else 'C'}${qpos[ref[4:]] + 1}"
            y = int(fixed) if fixed else year - 1 if prev else year
            cell = xl_rowcol_to_cell(pos[ref], COL[y], row_abs=bool(fixed), col_abs=bool(fixed))
            return cell
        return "=" + TOKEN.sub(sub, t)

    for kind, item, r in layout:
        if kind == "header":
            ws.write(r, 0, item, f["sec"])
            continue
        if kind == "hidden":
            name = item
            ws.write(r, 0, name, f["note"]); ws.write(r, 1, name)
            for y in HIST:
                v = H.ANNUAL[name][0].get(y)
                if v is not None:
                    ws.write_number(r, COL[y], v, fmt("#,##0;(#,##0)", "reported"))
                    ws.write_comment(r, COL[y], f"{H.DOC}, page {H.ANNUAL[name][1]}")
            continue
        row = item
        ws.write(r, 0, row.label, wb.add_format({"bold": row.bold}) if row.bold else None)
        ws.write(r, 1, row.name)
        for y in row.years:
            c = COL[y]
            if row.name in GROWTH and y in FCST:
                ws.write_number(r, c, model.values[(row.name, y)], fmt(row.fmt, "input"))
                continue
            t = template(row, y)
            if t is None:                                       # reported figure
                ws.write_number(r, c, model.values[(row.name, y)], fmt(row.fmt, "reported", row.bold))
                ws.write_comment(r, c, f"{H.DOC}, page {H.ANNUAL[row.name][1]}")
            else:
                ws.write_formula(r, c, render(t, y), fmt(row.fmt, "calc", row.bold),
                                 model.values[(row.name, y)] if cached else 0)

    _valuation_sheet(wb, f, fmt, model, pos, cached)
    _deal_sheet(wb, f, fmt, model, pos, cached)

    # ---------------------------------------------------------------- Checks
    ck = wb.add_worksheet("Checks")
    ck.set_column(0, 0, 60); ck.set_column(1, 1, 14)
    ck.write(0, 0, "Checks", f["title"])
    e = COL[EST]
    rev = xl_rowcol_to_cell(pos["revenue"], e); eps = xl_rowcol_to_cell(pos["eps"], e)
    bs = pos["bs_check"] + 1
    first, last = xl_col_to_name(COL[2019]), xl_col_to_name(COL[FCST[-1]])
    checks = [
        ("2021E revenue minus company outlook ($8,660m)", f"=Model!{rev}-{H.OUTLOOK_Q4['revenue_fy']}", "0.0"),
        ("2021E diluted EPS minus company outlook ($3.27)", f"=Model!{eps}-{H.OUTLOOK_Q4['eps_fy']}", "0.00"),
        ("Largest balance-sheet gap, any year", f"=MAX(ABS(MIN(Model!{first}{bs}:{last}{bs})),"
                                                f"ABS(MAX(Model!{first}{bs}:{last}{bs})))", "0.000"),
    ]
    for i, (label, formula, nf) in enumerate(checks):
        ck.write(2 + i, 0, label)
        ck.write_formula(2 + i, 1, formula, wb.add_format({"num_format": nf}))
    wb.close()
    return path


# A throwaway LibreOffice profile that recalculates Excel files on load (its default keeps stored results).
RECALC_ALWAYS = """<?xml version="1.0" encoding="UTF-8"?>
<oor:items xmlns:oor="http://openoffice.org/2001/registry" xmlns:xs="http://www.w3.org/2001/XMLSchema"
 xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
<item oor:path="/org.openoffice.Office.Calc/Formula/Load"><prop oor:name="OOXMLRecalcMode" oor:op="fuse">
<value>0</value></prop></item>
</oor:items>
"""


GRID_WACC = [0.060, 0.065, 0.070, 0.075, 0.080]
GRID_G = [0.020, 0.0225, 0.025, 0.0275, 0.030]
VCELL: dict[str, str] = {}          # name -> Valuation!cell, filled by _valuation_sheet


def _valuation_sheet(wb, f, fmt, model, pos, cached=True):
    from .valuation import DAMODARAN, DEAL_PRICE, MARGINAL_TAX, PRICE, PROXY, SHARES_OUT, SYNTHETIC_RATINGS, Valuation
    val = Valuation(model)
    ws = wb.add_worksheet("Valuation")
    ws.set_column(0, 0, 50); ws.set_column(1, 7, 12); ws.set_column(8, 8, 70)
    ws.write(0, 0, "Activision Blizzard: valuation as of 14 January 2022 ($m, except per share)", f["title"])
    ws.write(1, 0, "Discount rates from Damodaran's January 2022 data; cash flows from the Model sheet.", f["note"])
    M = lambda name, year: f"Model!{xl_rowcol_to_cell(pos[name], COL[year])}"
    num, pct, x1 = "#,##0;(#,##0)", "0.00%", '0.0"x"'
    r = 3
    V = model.values
    d, mult = val.dcf(), val.multiples()
    cv = {"debt": val.debt, "cash": val.cash, "equity_mv": val.equity_mv, "de": val.de, "beta": val.beta,
          "ke": val.cost_equity, "coverage": val.coverage, "spread": val.spread, "kd": val.cost_debt,
          "we": val.weight_equity, "wacc": val.wacc, "pv_fcf": d["pv_fcf"], "tv": d["terminal_value"],
          "pv_tv": d["pv_terminal"], "ev": d["ev"], "net_cash": d["net_cash"], "equity": d["equity"],
          "per_share": d["per_share"], "tv_share": d["tv_share"], "exit_multiple": d["exit_multiple"],
          "ebitda_2022": val.ebitda[2022], "ebitda_2023": val.ebitda[2023]}
    for k in ("unaffected", "deal"):
        cv[f"ev_{k}"] = mult[k]["ev"]
        cv[f"m22_{k}"], cv[f"m23_{k}"] = mult[k]["ev_ebitda_2022"], mult[k]["ev_ebitda_2023"]
    for y in (2022, 2023):
        cv[f"peer_{y}_lo"], cv[f"peer_{y}_hi"] = mult[f"peer_range_{y}"]

    def put(name, label, value=None, formula=None, nf=num, kind="calc", note=None, bold=False):
        nonlocal r
        ws.write(r, 0, label, wb.add_format({"bold": bold}) if bold else None)
        cell = xl_rowcol_to_cell(r, 1)
        if formula is None:
            ws.write_number(r, 1, value, fmt(nf, kind))
        else:
            ws.write_formula(r, 1, formula, fmt(nf, "calc", bold), cv.get(name, 0) if cached else 0)
        if note:
            ws.write(r, 8, note, f["note"])
        wb.define_name(f"val_{name}", f"=Valuation!${xl_col_to_name(1)}${r + 1}")
        VCELL[name] = f"Valuation!{cell}"
        r += 1
        return f"val_{name}"

    ws.write(r, 0, "Cost of capital", f["sec"]); r += 1
    put("price", "Share price, 14 January 2022 (last unaffected close)", PRICE, nf="0.00", kind="input",
        note="atvi_close_2022-01-14.json; consistent with the proxy's 45.3% premium for $95.00")
    put("shares_out", "Shares outstanding (m)", SHARES_OUT, nf="0.0", kind="input", note="10-Q cover, 26 Oct 2021")
    put("riskfree", "Risk-free rate", DAMODARAN["riskfree"], nf=pct, kind="input",
        note="Damodaran: 10-year Treasury at the start of 2022 (histimpl.xls)")
    put("erp", "Equity risk premium", DAMODARAN["erp"], nf=pct, kind="input",
        note="Damodaran: implied premium (FCFE) at the start of 2022 (histimpl.xls)")
    put("beta_u", "Unlevered beta, Software (Entertainment)", DAMODARAN["unlevered_beta"], nf="0.000",
        kind="input", note="Damodaran January 2022, corrected for cash, 88 firms (betas21.xls)")
    put("tax_m", "Marginal tax rate (debt)", MARGINAL_TAX, nf=pct, kind="input", note="US federal rate")
    put("g", "Perpetual growth after 2026", val.growth, nf=pct, kind="input",
        note="Allen & Company used 2.25%-2.75%")
    put("debt", "Debt, end 2021E", formula=f"={M('ltd', EST)}")
    put("cash", "Cash, end 2021E", formula=f"={M('cash', EST)}")
    put("equity_mv", "Market value of equity", formula="=val_price*val_shares_out")
    put("de", "Debt / equity (market)", formula="=val_debt/val_equity_mv", nf=pct)
    put("beta", "Levered beta", formula="=val_beta_u*(1+(1-val_tax_m)*val_de)", nf="0.000")
    put("ke", "Cost of equity", formula="=val_riskfree+val_beta*val_erp", nf=pct, bold=True)
    put("coverage", "Interest coverage, 2021E (EBIT / interest expense)",
        formula=f"={M('ebit', EST)}/(val_debt*in_debt_rate)", nf='0.0"x"')
    # synthetic rating table, ascending for LOOKUP
    tbl = sorted(SYNTHETIC_RATINGS)
    t0 = r
    put("spread", "Default spread (synthetic rating, Damodaran large-firm table)",
        formula=f"=LOOKUP(val_coverage,$K${t0 + 2}:$K${t0 + 1 + len(tbl)},$M${t0 + 2}:$M${t0 + 1 + len(tbl)})",
        nf=pct)
    ws.write_row(t0, 10, ["Min coverage", "Rating", "Spread Jan 2022"], f["head"])
    for i, (lo, rating, sp) in enumerate(tbl):
        ws.write_number(t0 + 1 + i, 10, max(lo, -99), fmt("0.00", "input"))
        ws.write(t0 + 1 + i, 11, rating)
        ws.write_number(t0 + 1 + i, 12, sp, fmt(pct, "input"))
    put("kd", "Pre-tax cost of debt", formula="=val_riskfree+val_spread", nf=pct)
    put("we", "Weight of equity", formula="=val_equity_mv/(val_equity_mv+val_debt)", nf=pct)
    put("wacc", "WACC", formula="=val_we*val_ke+(1-val_we)*val_kd*(1-val_tax_m)", nf=pct, bold=True)

    # ---------------------------------------------------------------- free cash flow
    r += 1
    ws.write(r, 0, "Unlevered free cash flow (share-based compensation treated as a cost)", f["sec"])
    for j, y in enumerate(FCST):
        ws.write(r, 1 + j, f"{y}E", f["head"])
    r += 1
    first = r
    cols = {y: 1 + j for j, y in enumerate(FCST)}
    wc = lambda y: "=" + "+".join(M(f"d_{w}", y) for w in ["ar", "swdev", "oca", "ap", "defrev", "accrued"])
    lines = [
        ("ebit", "Operating income", lambda y: f"={M('ebit', y)}"),
        ("nopat", "Less tax at the effective rate", lambda y: f"=-{M('ebit', y)}*in_tax_rate"),
        ("da", "Depreciation and amortization", lambda y: f"={M('dep', y)}+{M('amort', y)}"),
        ("capex", "Capital expenditure", lambda y: f"=-{M('capex', y)}"),
        ("wc", "Change in working capital", wc),
    ]
    rowof = {}
    wcv = lambda y: sum(V[(f"d_{w}", y)] for w in ["ar", "swdev", "oca", "ap", "defrev", "accrued"])
    cache_of = {"ebit": lambda y: V[("ebit", y)], "nopat": lambda y: -V[("ebit", y)] * val.tax,
              "da": lambda y: V[("dep", y)] + V[("amort", y)], "capex": lambda y: -V[("capex", y)], "wc": wcv}
    for key, label, fn in lines:
        ws.write(r, 0, label)
        for y in FCST:
            ws.write_formula(r, cols[y], fn(y), fmt(num), cache_of[key](y) if cached else 0)
        rowof[key] = r
        r += 1
    ws.write(r, 0, "Unlevered free cash flow", wb.add_format({"bold": True}))
    for y in FCST:
        c = cols[y]
        ws.write_formula(r, c, "=SUM(" + xl_rowcol_to_cell(first, c) + ":" + xl_rowcol_to_cell(r - 1, c) + ")",
                         fmt(num, "calc", True), val.ufcf[y] if cached else 0)
    rowof["ufcf"] = r
    VCELL["ufcf_row"] = r
    r += 1
    ws.write(r, 0, "Years from 31 December 2021")
    for y in FCST:
        ws.write_number(r, cols[y], y - EST, fmt("0"))
    rowof["t"] = r
    r += 1
    ws.write(r, 0, "Present value at WACC")
    for y in FCST:
        c = cols[y]
        ws.write_formula(r, c, f"={xl_rowcol_to_cell(rowof['ufcf'], c)}/(1+val_wacc)^{xl_rowcol_to_cell(rowof['t'], c)}",
                         fmt(num), val.ufcf[y] / (1 + val.wacc) ** (y - EST) if cached else 0)
    rowof["pv"] = r
    r += 1
    U = f"$B${rowof['ufcf'] + 1}:$F${rowof['ufcf'] + 1}"
    T = f"$B${rowof['t'] + 1}:$F${rowof['t'] + 1}"
    last_u = f"$F${rowof['ufcf'] + 1}"
    VCELL["U"], VCELL["T"], VCELL["last_u"] = U, T, last_u

    # ---------------------------------------------------------------- DCF
    r += 1
    ws.write(r, 0, "Discounted cash flow", f["sec"]); r += 1
    put("pv_fcf", "Present value of 2022E-2026E cash flows", formula=f"=SUM(B{rowof['pv'] + 1}:F{rowof['pv'] + 1})")
    put("tv", "Terminal value at end 2026 (Gordon growth)", formula=f"={last_u}*(1+val_g)/(val_wacc-val_g)")
    put("pv_tv", "Present value of terminal value", formula="=val_tv/(1+val_wacc)^5")
    put("ev", "Enterprise value", formula="=val_pv_fcf+val_pv_tv", bold=True)
    put("net_cash", "Plus net cash, end 2021E", formula="=val_cash-val_debt")
    put("equity", "Equity value", formula="=val_ev+val_net_cash")
    put("per_share", "Value per diluted share ($)", formula="=val_equity/in_shares_dil", nf="0.00", bold=True)
    put("tv_share", "Terminal value as share of enterprise value", formula="=val_pv_tv/val_ev", nf="0%")
    a26 = f"{M('ebit', 2026)}+{M('dep', 2026)}+{M('amort', 2026)}+{M('sbc', 2026)}+{M('c_restr', 2026)}"
    put("exit_multiple", "Implied exit multiple of 2026E adjusted EBITDA", formula=f"=val_tv/({a26})", nf=x1)

    # ---------------------------------------------------------------- multiples
    r += 1
    ws.write(r, 0, "Multiples (adjusted EBITDA: before share-based compensation and restructuring)", f["sec"]); r += 1
    for y in (2022, 2023):
        a = f"{M('ebit', y)}+{M('dep', y)}+{M('amort', y)}+{M('sbc', y)}+{M('c_restr', y)}"
        put(f"ebitda_{y}", f"Adjusted EBITDA {y}E", formula=f"={a}",
            note=f"management: ${PROXY['mgmt_ebitda'][y - 2022]:,}m (merger proxy)")
    put("deal_price", "Deal price ($)", DEAL_PRICE, nf="0.00", kind="input")
    for name, price in [("unaffected", "val_price"), ("deal", "val_deal_price")]:
        put(f"ev_{name}", f"Enterprise value at the {name} price", formula=f"={price}*in_shares_dil-val_net_cash")
        put(f"m22_{name}", f"  EV / adjusted EBITDA 2022E, {name}", formula=f"=val_ev_{name}/val_ebitda_2022", nf=x1)
        put(f"m23_{name}", f"  EV / adjusted EBITDA 2023E, {name}", formula=f"=val_ev_{name}/val_ebitda_2023", nf=x1)
    for y, key in [(2022, "comps_2022_multiple"), (2023, "comps_2023_multiple")]:
        lo, hi = PROXY[key]
        for tag, mlt in [("lo", lo), ("hi", hi)]:
            put(f"peer_{y}_{tag}", f"Value per share at {mlt}x {y}E (Allen & Company peer range)",
                formula=f"=({mlt}*val_ebitda_{y}+val_net_cash)/in_shares_dil", nf="0.00")

    # ---------------------------------------------------------------- sensitivity
    r += 1
    ws.write(r, 0, "Value per share: WACC (rows) and perpetual growth (columns)", f["sec"]); r += 1
    for j, g in enumerate(GRID_G):
        ws.write_number(r, 1 + j, g, fmt(pct, "input"))
    gr = r
    r += 1
    VCELL["grid"] = (r, 1)
    gridv = val.grid(GRID_WACC, GRID_G)
    for i, w in enumerate(GRID_WACC):
        ws.write_number(r + i, 0, w, fmt(pct, "input"))
        for j, _ in enumerate(GRID_G):
            wc_, gc_ = f"$A{r + i + 1}", f"{xl_col_to_name(1 + j)}${gr + 1}"
            ws.write_formula(r + i, 1 + j,
                             f"=(SUMPRODUCT({U}/(1+{wc_})^{T})+{last_u}*(1+{gc_})/({wc_}-{gc_})/(1+{wc_})^5"
                             f"+val_net_cash)/in_shares_dil", fmt("0.00"), gridv[i][j] if cached else 0)
    r += len(GRID_WACC) + 1

    # ---------------------------------------------------------------- benchmark
    ws.write(r, 0, "Benchmark: merger proxy, dated 21 March 2022 (after the valuation date; comparison only)", f["sec"])
    r += 1
    ws.write_row(r, 1, ["Low $", "High $"], f["head"]); r += 1
    for label, (lo, hi), note in [
            ("Allen & Company: DCF", PROXY["dcf_range"],
             "management forecasts, discount rates 6.5%-8.0%, perpetual growth 2.25%-2.75%"),
            ("Allen & Company: peers, 2022E EBITDA", PROXY["comps_2022_range"], "13.5x-18.0x; EA, Take-Two, Ubisoft"),
            ("Allen & Company: peers, 2023E EBITDA", PROXY["comps_2023_range"], "12.5x-15.0x"),
            ("Allen & Company: precedent transactions", PROXY["precedents_range"], "14.0x-20.0x LTM EBITDA")]:
        ws.write(r, 0, label)
        ws.write_number(r, 1, lo, fmt("0.00", "reported")); ws.write_number(r, 2, hi, fmt("0.00", "reported"))
        ws.write(r, 8, note, f["note"])
        r += 1
    ws.write(r, 0, "Management unlevered free cash flow, 2022E-2026E")
    for j, x in enumerate(PROXY["mgmt_ufcf"]):
        ws.write_number(r, 1 + j, x, fmt(num, "reported"))


DCELL: dict[str, str] = {}


def _deal_sheet(wb, f, fmt, model, pos, cached=True):
    from .deal import ATVI_2022, ATVI_2022_DOC, MSFT, NOTE8, VWAP_PREMIUM, Deal
    d = Deal(model)
    acc, al, pr, fi = d.accretion(), d.allocation(), d.premium(), d.financing()
    ws = wb.add_worksheet("Deal")
    ws.set_column(0, 0, 58); ws.set_column(1, 6, 19); ws.set_column(7, 7, 70)
    ws.write(0, 0, "Microsoft / Activision Blizzard: the deal from Microsoft's side ($m, except per share)", f["title"])
    ws.write(1, 0, "Blue: from filings (hover for the page). Yellow: assumption. Black: formula.", f["note"])
    M = lambda name, year: f"Model!{xl_rowcol_to_cell(pos[name], COL[year])}"
    num, pct, ps = "#,##0;(#,##0)", "0.0%", "0.00"
    r = 3

    def put(name, label, value=None, formula=None, nf=num, kind="calc", note=None, cache=0.0, bold=False):
        nonlocal r
        ws.write(r, 0, label, wb.add_format({"bold": bold}) if bold else None)
        if formula is None:
            ws.write_number(r, 1, value, fmt(nf, kind))
        else:
            ws.write_formula(r, 1, formula, fmt(nf, "calc", bold), cache if cached else 0)
        if note:
            if kind == "reported":
                ws.write_comment(r, 1, note)
            ws.write(r, 7, note, f["note"])
        wb.define_name(f"deal_{name}", f"=Deal!$B${r + 1}")
        DCELL[name] = f"B{r + 1}"
        r += 1

    def cite(key):
        val, doc, page = MSFT[key]
        return val, f"{doc}, page {page}"

    ws.write(r, 0, "Price", f["sec"]); r += 1
    put("premium", "Premium to the unaffected price", formula="=val_deal_price/val_price-1", nf=pct, cache=pr["premium"])
    put("premium_paid", "Premium paid ($m)", formula="=(val_deal_price-val_price)*in_shares_dil",
        cache=pr["premium_paid"])
    put("equity_value", "Equity value at $95.00", formula="=val_deal_price*in_shares_dil", cache=pr["equity_value"])
    put("ev", "Enterprise value (less net cash, end 2021E)", formula="=deal_equity_value-val_net_cash",
        cache=pr["enterprise_value"])
    put("vwap", "Implied 30-day average price (50.3% premium, merger proxy)",
        formula=f"=val_deal_price/(1+{VWAP_PREMIUM})", nf=ps, cache=pr["vwap_30d"])
    put("vs_dcf", "Offer against the DCF value per share", formula="=val_deal_price/val_per_share-1", nf=pct,
        cache=pr["price_vs_dcf"])

    r += 1; ws.write(r, 0, "Financing: all cash", f["sec"]); r += 1
    for key, label in [("fy2021_cash_investments", "Microsoft cash and short-term investments, June 2021"),
                       ("fy2020_cash_investments", "Microsoft cash and short-term investments, June 2020"),
                       ("fy2021_interest_income", "Microsoft interest and dividends income, FY2021")]:
        val, note = cite(key)
        put(key, label, val, kind="reported", note=note)
    put("share_of_cash", "Equity value as share of cash and investments",
        formula="=deal_equity_value/deal_fy2021_cash_investments", nf=pct, cache=fi["share_of_cash"])
    put("yield_2021", "Pre-tax yield on cash, FY2021",
        formula="=deal_fy2021_interest_income/AVERAGE(deal_fy2021_cash_investments,deal_fy2020_cash_investments)",
        nf="0.00%", cache=d.yield_2021)

    r += 1; ws.write(r, 0, "Microsoft FY2023 (to June 2023), reported", f["sec"]); r += 1
    for key, label, nf in [("fy2023_net_income", "Net income", num), ("fy2023_pretax", "Income before taxes", num),
                           ("fy2023_tax", "Provision for income taxes", num),
                           ("fy2023_diluted_shares", "Diluted shares (m)", num), ("fy2023_eps", "Diluted EPS ($)", ps),
                           ("fy2023_cash_investments", "Cash and short-term investments, June 2023", num),
                           ("fy2022_cash_investments", "Cash and short-term investments, June 2022", num),
                           ("fy2023_interest_income", "Interest and dividends income, FY2023", num)]:
        val, note = cite(key)
        put(key, label, val, nf=nf, kind="reported", note=note)
    put("tax", "Effective tax rate", formula="=deal_fy2023_tax/deal_fy2023_pretax", nf=pct, cache=d.tax)
    put("yield_2023", "Pre-tax yield on cash, FY2023",
        formula="=deal_fy2023_interest_income/AVERAGE(deal_fy2023_cash_investments,deal_fy2022_cash_investments)",
        nf="0.00%", cache=d.yield_2023)

    r += 1; ws.write(r, 0, "Purchase accounting", f["sec"]); r += 1
    put("int_share", "Intangibles as share of price (announcement assumption)", d.intangible_share, nf=pct,
        kind="input", note="reported: 29% (Note 8)")
    put("int_life", "Average life of intangibles, years (announcement assumption)", d.intangible_life, nf="0.0",
        kind="input", note="reported: 24 years marketing, 4 years technology and customer")
    note8 = "MSFT_10K_FY2024, Note 8"
    put("price_actual", "Purchase price (Note 8)", NOTE8["purchase_price"], kind="reported", note=note8)
    for k, label in [("marketing", "Marketing-related intangibles"), ("technology", "Technology-based intangibles"),
                     ("customer", "Customer-related intangibles")]:
        a, life = NOTE8[k]
        put(f"{k}_amount", f"{label} ($m)", a, kind="reported", note=note8)
        put(f"{k}_life", f"  weighted life, years", life, nf="0", kind="reported", note=note8)
    put("amort_announcement", "First-year amortization, announcement assumptions",
        formula="=deal_int_share*deal_equity_value/deal_int_life", cache=acc["first_year_amortization"]["announcement"])
    put("amort_actual", "First-year amortization, reported allocation",
        formula="=deal_marketing_amount/deal_marketing_life+deal_technology_amount/deal_technology_life"
                "+deal_customer_amount/deal_customer_life", cache=acc["first_year_amortization"]["actual"])
    put("atvi_ni", "Activision net income, July 2022 - June 2023 (forecast)",
        formula=f"=({M('net_income', 2022)}+{M('net_income', 2023)})/2", cache=d.atvi_ni_fy2023)
    put("atvi_amort", "Activision's own amortization in that period (forecast)",
        formula=f"=({M('amort', 2022)}+{M('amort', 2023)})/2", cache=d.atvi_amort_fy2023)
    put("atvi_ni_actual", "Activision net income 2022, reported", ATVI_2022["net_income"][0], kind="reported",
        note=f"{ATVI_2022_DOC}, page {ATVI_2022['net_income'][1]}")

    r += 1
    ws.write(r, 0, "Microsoft FY2023 diluted EPS with Activision from 1 July 2022", f["sec"])
    cols = [("Announcement", "announcement"), ("Reported allocation", "actual_ppa"),
            ("No forgone interest", "actual_ppa_ex_interest"), ("Actual earnings", "rebuilt_with_actual_earnings")]
    for j, (h, _) in enumerate(cols):
        ws.write(r, 1 + j, h, f["head"])
    ws.write(r, 5, "Microsoft", f["head"])
    r += 1
    spec = {  # (amortization, price, yield, interest on?, Activision earnings)
        "announcement": ("deal_amort_announcement", "deal_equity_value", "deal_yield_2021", 1, "deal_atvi_ni"),
        "actual_ppa": ("deal_amort_actual", "deal_price_actual", "deal_yield_2023", 1, "deal_atvi_ni"),
        "actual_ppa_ex_interest": ("deal_amort_actual", "deal_price_actual", "deal_yield_2023", 0, "deal_atvi_ni"),
        "rebuilt_with_actual_earnings": ("deal_amort_actual", "deal_price_actual", "deal_yield_2023", 0,
                                         "deal_atvi_ni_actual"),
    }
    lines = ["Microsoft standalone net income", "Plus Activision net income", "Less new amortization after tax",
             "Less forgone interest after tax", "Pro forma net income", "Pro forma diluted EPS ($)",
             "Accretion / (dilution)"]
    top = r
    for i, label in enumerate(lines):
        ws.write(top + i, 0, label, wb.add_format({"bold": i >= 4}) if i >= 4 else None)
    for j, (_, key) in enumerate(cols):
        am, pr_, yl, on, ni = spec[key]
        c = 1 + j
        col = xl_col_to_name(c)
        res = acc[key]
        cells = [
            ("=deal_fy2023_net_income", MSFT["fy2023_net_income"][0], num),
            (f"={ni}", res["atvi_net_income"], num),
            (f"=-({am}-deal_atvi_amort)*(1-deal_tax)", -res["amortization_after_tax"], num),
            (f"=-{on}*{pr_}*{yl}*(1-deal_tax)", -res["forgone_interest_after_tax"], num),
            (f"=SUM({col}{top + 1}:{col}{top + 4})", res["net_income"], num),
            (f"={col}{top + 5}/deal_fy2023_diluted_shares", res["eps"], ps),
            (f"={col}{top + 6}/deal_fy2023_eps-1", res["accretion"], pct),
        ]
        for i, (fml, cv, nf) in enumerate(cells):
            ws.write_formula(top + i, c, fml, fmt(nf, "calc", i >= 4), cv if cached else 0)
        DCELL[f"eps_{key}"] = f"{col}{top + 6}"
    ws.write_number(top + 4, 5, NOTE8["pro_forma_fy2023_net_income"], fmt(num, "reported", True))
    ws.write_number(top + 5, 5, NOTE8["pro_forma_fy2023_eps"], fmt(ps, "reported", True))
    ws.write_comment(top + 5, 5, "MSFT_10K_FY2024, Note 8: unaudited pro forma, as if acquired 1 July 2022")
    ws.write_formula(top + 6, 5, f"=F{top + 6}/deal_fy2023_eps-1", fmt(pct, "calc", True),
                     acc["microsoft_reported"]["accretion"] if cached else 0)
    r = top + len(lines) + 1

    ws.write(r, 0, "Goodwill", f["sec"]); r += 1
    put("identifiable", "Identifiable net assets, end 2023E (equity less goodwill and intangibles)",
        formula=f"={M('equity', 2023)}-{M('goodwill', 2023)}-{M('intangibles', 2023)}",
        cache=al["identifiable_net_assets"])
    put("new_intangibles", "New intangibles at the assumed share", formula="=deal_int_share*deal_price_actual",
        cache=al["intangibles"])
    put("goodwill", "Goodwill estimated", bold=True,
        formula="=deal_price_actual-deal_identifiable-deal_new_intangibles+0.21*deal_new_intangibles",
        cache=al["goodwill"])
    put("goodwill_actual", "Goodwill reported (Note 8)", NOTE8["goodwill"], kind="reported", note=note8)


def recalc_check(model: Model | None = None, tol: float = 1e-6) -> dict:
    """Write the workbook without stored results, recalculate it in LibreOffice, and compare every formula cell
    with the Python model."""
    import openpyxl
    model = model or Model()
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        return {"skipped": "LibreOffice not found"}
    with tempfile.TemporaryDirectory() as tmp:
        src = write(Path(tmp) / "in" / "model.xlsx", model, cached=False)
        profile = Path(tmp) / "profile"
        (profile / "user").mkdir(parents=True)
        (profile / "user" / "registrymodifications.xcu").write_text(RECALC_ALWAYS, encoding="utf-8")
        subprocess.run([soffice, f"-env:UserInstallation={profile.as_uri()}", "--headless", "--calc",
                        "--convert-to", "xlsx:Calc MS Excel 2007 XML", "--outdir", tmp, str(src)],
                       check=True, capture_output=True, timeout=180)
        wb = openpyxl.load_workbook(Path(tmp) / "model.xlsx", data_only=True)
    ws = wb["Model"]
    pos, _ = _layout(model)
    compared, worst = 0, (0.0, None)
    for row in model.rows:
        for y in row.years:
            if template(row, y) is None:
                continue
            got = ws.cell(pos[row.name] + 1, COL[y] + 1).value
            want = model.values[(row.name, y)]
            if not isinstance(got, (int, float)):
                return {"compared": compared, "error": f"{row.name} {y}: {got!r}"}
            err = abs(got - want) / max(1.0, abs(want))
            compared += 1
            if err > worst[0]:
                worst = (err, f"{row.name} {y}")
    # valuation sheet against cvm.model.valuation
    from .valuation import Valuation
    val = Valuation(model)
    d, mult = val.dcf(), val.multiples()
    want = {"wacc": val.wacc, "ke": val.cost_equity, "beta": val.beta, "spread": val.spread, "kd": val.cost_debt,
            "coverage": val.coverage, "pv_fcf": d["pv_fcf"], "tv": d["terminal_value"], "ev": d["ev"],
            "net_cash": d["net_cash"], "per_share": d["per_share"], "exit_multiple": d["exit_multiple"],
            "ebitda_2022": val.ebitda[2022], "ebitda_2023": val.ebitda[2023],
            "m22_unaffected": mult["unaffected"]["ev_ebitda_2022"], "m22_deal": mult["deal"]["ev_ebitda_2022"],
            "peer_2022_lo": mult["peer_range_2022"][0], "peer_2022_hi": mult["peer_range_2022"][1]}
    vs = wb["Valuation"]

    def cell(ref):
        c = ref.split("!")[1]
        return vs[c].value
    for name, w_ in want.items():
        got = cell(VCELL[name])
        if not isinstance(got, (int, float)):
            return {"compared": compared, "error": f"valuation {name}: {got!r}"}
        err = abs(got - w_) / max(1.0, abs(w_))
        compared += 1
        if err > worst[0]:
            worst = (err, f"valuation {name}")
    r0, c0 = VCELL["grid"]
    grid = val.grid(GRID_WACC, GRID_G)
    for i in range(len(GRID_WACC)):
        for j in range(len(GRID_G)):
            got = vs.cell(r0 + i + 1, c0 + j + 1).value
            err = abs(got - grid[i][j]) / max(1.0, abs(grid[i][j]))
            compared += 1
            if err > worst[0]:
                worst = (err, f"grid {i},{j}")
    from .deal import Deal
    dl = Deal(model)
    acc = dl.accretion()
    dwant = {f"eps_{k}": acc[k]["eps"] for k in ["announcement", "actual_ppa", "actual_ppa_ex_interest",
                                                 "rebuilt_with_actual_earnings"]}
    dwant.update(premium=dl.premium()["premium"], goodwill=dl.allocation()["goodwill"],
                 amort_actual=acc["first_year_amortization"]["actual"], share_of_cash=dl.financing()["share_of_cash"])
    ds = wb["Deal"]
    for name, w_ in dwant.items():
        got = ds[DCELL[name]].value
        if not isinstance(got, (int, float)):
            return {"compared": compared, "error": f"deal {name}: {got!r}"}
        err = abs(got - w_) / max(1.0, abs(w_))
        compared += 1
        if err > worst[0]:
            worst = (err, f"deal {name}")
    checks = {wb["Checks"].cell(r, 1).value: wb["Checks"].cell(r, 2).value for r in range(3, 6)}
    return {"compared": compared, "max_rel_error": worst[0], "worst": worst[1], "ok": worst[0] <= tol,
            "checks": checks}
