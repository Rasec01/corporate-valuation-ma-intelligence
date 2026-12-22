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
    checks = {wb["Checks"].cell(r, 1).value: wb["Checks"].cell(r, 2).value for r in range(3, 6)}
    return {"compared": compared, "max_rel_error": worst[0], "worst": worst[1], "ok": worst[0] <= tol,
            "checks": checks}
