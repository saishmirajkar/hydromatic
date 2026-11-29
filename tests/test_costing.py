"""The cost engine must reproduce the original 'Straight' sheet exactly."""

from pathlib import Path

import pytest
from openpyxl import load_workbook

from hydroquote import CostInputs, CostRates, Material, PartSpec, compute_cost

SHEET = Path(__file__).resolve().parent.parent / "samples" / "cost_sheet.xlsx"


def _rows():
    if not SHEET.exists():  # samples are not in the repo; see README
        return
    ws = load_workbook(SHEET, data_only=True)["Straight"]
    for r in range(2, ws.max_row + 1):
        v = {c: ws[f"{c}{r}"].value for c in
             ("B", "C", "D", "E", "F", "G", "J", "K", "L", "M", "N", "O", "P", "Q", "R", "S", "T",
              "U", "V", "W", "X", "Y", "Z", "AA")}
        if v["B"]:
            yield v


@pytest.mark.skipif(not SHEET.exists(), reason="samples/cost_sheet.xlsx not present")
@pytest.mark.parametrize("row", list(_rows()) or [None], ids=lambda r: r["B"].strip() if r else "none")
def test_matches_original_sheet(row):
    part = PartSpec(description=row["B"], material=row["D"], shape=row["E"],
                    bar_size=row["F"], overall_length=row["G"])
    cost_in = CostInputs(quantity=row["C"], raw_material_rate=row["K"], caps=row["Q"],
                         crimp_n=row["R"], nut_red_n=row["S"], ferrule_wn=row["T"], cn=row["U"],
                         was=row["V"], o_ring=row["W"], sr_ring=row["X"], margin=row["Z"],
                         setting_time_min=0)  # the Straight sheet has no setting column
    c = compute_cost(part, cost_in, row["N"])
    assert c.rm_weight_kg == pytest.approx(row["J"])
    assert c.rm_cost == pytest.approx(row["L"])
    assert c.cutting == pytest.approx(row["M"])
    assert c.machining == pytest.approx(row["O"])
    assert c.plating == pytest.approx(row["P"])
    assert c.net == pytest.approx(row["Y"])
    assert c.selling_price == pytest.approx(row["AA"])


def test_nut_and_ferrule_optional():
    part = PartSpec(description="x", bar_size=19, overall_length=30)
    base = compute_cost(part, CostInputs(nut_red_n=20, ferrule_wn=10), 4.5)
    incl = compute_cost(part, CostInputs(nut_red_n=20, ferrule_wn=10), 4.5, include_nut_ferrule=True)
    assert incl.net == pytest.approx(base.net + 30)


@pytest.mark.parametrize("qty, expected", [(50, 13.176), (5, 131.76), (500, 1.3176)])
def test_setting_rate_matches_bosch_sheet(qty, expected):
    """Bosch sheet column L: =(180*3.66)/Qty, part of Net."""
    part = PartSpec(description="x", bar_size=22, overall_length=31.5)
    without = compute_cost(part, CostInputs(quantity=qty, setting_time_min=0), 4.5)
    with_setting = compute_cost(part, CostInputs(quantity=qty, setting_time_min=180), 4.5,
                                CostRates(setting_rate_rs_per_min=3.66))
    assert with_setting.setting == pytest.approx(expected)
    assert with_setting.net == pytest.approx(without.net + expected)
    assert with_setting.selling_price == pytest.approx((without.net + expected) * 1.3)


def test_setting_with_zero_quantity_is_zero():
    part = PartSpec(description="x", bar_size=22, overall_length=31.5)
    assert compute_cost(part, CostInputs(quantity=0), 4.5).setting == 0


def test_every_rate_is_used():
    """Changing each rate moves exactly the cost item that uses it."""
    part = PartSpec(description="x", material="BR", shape="R", bar_size=20, overall_length=26)
    ci = CostInputs(quantity=50, raw_material_rate=95, caps=7, margin=1.35)
    rates = CostRates(machining_rate_rs_per_min=3.66, cutting_rs_per_mm=0.07, plating_rate=25,
                      round_area_factor=0.7854, facing_allowance_mm=6,
                      materials={"CS": Material(density=7.85, rm_rate=85),
                                 "BR": Material(density=8.45, rm_rate=900)})
    c = compute_cost(part, ci, 8, rates)
    weight = 0.7854 * 8.45 * 2.0 * 2.0 * 3.2 / 1000
    assert c.rm_weight_kg == pytest.approx(weight)
    assert c.rm_cost == pytest.approx(weight * 95)
    assert c.setting == pytest.approx(180 * 3.66 / 50)
    assert c.cutting == pytest.approx(20 * 0.07)
    assert c.machining == pytest.approx(8 * 3.66)
    assert c.plating == pytest.approx(weight * 0.6 * 25)
    assert c.selling_price == pytest.approx(
        (weight * 95 + 180 * 3.66 / 50 + 1.4 + 8 * 3.66 + weight * 15 + 7) * 1.35)


def test_unknown_material_falls_back_to_cs_density():
    part = PartSpec(description="x", material="XYZ", bar_size=19, overall_length=30)
    assert compute_cost(part, CostInputs(), 4).rm_weight_kg == pytest.approx(
        compute_cost(part.model_copy(update={"material": "CS"}), CostInputs(), 4).rm_weight_kg)
