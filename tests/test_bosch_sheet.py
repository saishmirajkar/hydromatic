"""Every standard row of the client's Bosch costing sheet is reproduced by setting the rates.

The sheet is client data and is not committed; put it at samples/bosch_sheet.xlsx to run this.
Each row's own constants (hex/round factor, density, RM rate, setting, cutting, machining,
plating) are read from its formulas, turned into CostRates, and the selling price compared.
"""

import re
from pathlib import Path

import pytest
from openpyxl import load_workbook

from hydroquote import CostInputs, CostRates, Material, PartSpec, compute_cost

SHEET = Path(__file__).resolve().parent.parent / "samples" / "bosch_sheet.xlsx"
NUM = r"([0-9.]+)"


def _rows():
    if not SHEET.exists():
        return []
    f = load_workbook(SHEET).active
    v = load_workbook(SHEET, data_only=True).active
    rows = []
    for r in range(1, f.max_row + 1):
        qty, sp = f[f"D{r}"].value, v[f"U{r}"].value
        j, k, l_, m, o, p = (str(f[f"{c}{r}"].value) for c in "JKLMOP")
        if not isinstance(qty, (int, float)) or not isinstance(sp, (int, float)) or not sp:
            continue
        if f[f"H{r}"].value != f"=(F{r}/10)" or f[f"I{r}"].value != f"=(G{r}+6)/10":
            continue  # a row pointing at another row's cells; not a standard row
        jm = re.fullmatch(rf"={NUM}\*{NUM}\*H{r}\*H{r}\*I{r}/1000", j)
        km = re.fullmatch(rf"=J{r}\*{NUM}", k)
        lm = re.fullmatch(rf"=\({NUM}\*{NUM}\)/D{r}", l_)
        mm = re.fullmatch(rf"=F{r}\*{NUM}", m)
        om = re.fullmatch(rf"=N{r}\*{NUM}", o)
        pm = re.fullmatch(rf"=J{r}\*{NUM}\*{NUM}", p)
        if not all((jm, km, lm, mm, om, pm)):
            continue
        rows.append(dict(
            row=r, qty=qty, y=f[f"F{r}"].value, length=f[f"G{r}"].value, ct=f[f"N{r}"].value or 0,
            o_ring=f[f"Q{r}"].value or 0, caps=f[f"R{r}"].value or 0, margin=f[f"T{r}"].value,
            area=float(jm[1]), density=float(jm[2]), rm=float(km[1]),
            setting_min=float(lm[1]), setting_rate=float(lm[2]), cut=float(mm[1]),
            mc=float(om[1]), pf=float(pm[1]), pr=float(pm[2]), expected=sp))
    return rows


ROWS = _rows()


@pytest.mark.skipif(not ROWS, reason="samples/bosch_sheet.xlsx not present")
@pytest.mark.parametrize("row", ROWS or [None], ids=lambda r: f"row{r['row']}" if r else "none")
def test_bosch_row(row):
    rates = CostRates(
        machining_rate_rs_per_min=row["mc"], setting_rate_rs_per_min=row["setting_rate"],
        cutting_rs_per_mm=row["cut"], plating_factor=row["pf"], plating_rate=row["pr"],
        hex_area_factor=row["area"], round_area_factor=row["area"],
        materials={"CS": Material(density=row["density"], rm_rate=row["rm"])})
    part = PartSpec(description="x", bar_size=row["y"], overall_length=row["length"])
    cost = CostInputs(quantity=row["qty"], raw_material_rate=row["rm"],
                      setting_time_min=row["setting_min"], o_ring=row["o_ring"], caps=row["caps"],
                      margin=row["margin"])
    assert compute_cost(part, cost, row["ct"], rates).selling_price == pytest.approx(row["expected"])
