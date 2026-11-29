"""The cost sheet, formula for formula, with every constant taken from CostRates.

With the default rates this is the 'Straight' sheet (column letters below):

    H  Hex          = Y / 10                        (bar size in cm)
    I  Tl           = (L + 6) / 10                  (billet length in cm, 6 mm facing allowance)
    J  RM weight    = 0.8666 * 7.85 * H * H * I / 1000   (kg, hex bar)
    L  RM cost      = J * K
    M  Cutting      = Y * 0.06
    O  Machining    = N * 3.75                      (N = cycle time, min)
    P  Plating      = J * 0.6 * 24
    Y  Net          = L + M + O + P + Q + R + U + V + W + X
    AA S.P.         = Net * Mgn

Setting rate (from the Bosch costing sheet, where it is column L):

    Setting      = (setting time min * setting rate Rs/min) / Quantity
                   e.g. (180 * 3.66) / 50, included in Net.

The one-off machine setting for a batch is spread over the order quantity, so it
matters most on small orders. Set ``setting_time_min`` to 0 to leave it out.

Note: columns S (NUT|RED N) and T (FERULE/WN) are filled in the original sheet
but are *not* part of Net. That behaviour is kept here on purpose so results
match the workbook; see ``include_nut_ferrule`` to change it.
"""

from __future__ import annotations

from pydantic import BaseModel

from .models import CostInputs, PartSpec
from .rates import CostRates


class CostBreakdown(BaseModel):
    hex_cm: float
    tl_cm: float
    rm_weight_kg: float
    rm_cost: float
    setting: float
    cutting: float
    cycle_time_min: float
    machining: float
    plating: float
    bought_out: float
    net: float
    selling_price: float
    total_value: float


def compute_cost(
    part: PartSpec,
    cost: CostInputs,
    cycle_time_min: float,
    rates: CostRates | None = None,
    include_nut_ferrule: bool = False,
) -> CostBreakdown:
    r = rates or CostRates()
    y, length = part.bar_size, part.overall_length
    hex_cm = y / 10
    tl_cm = (length + r.facing_allowance_mm) / 10
    area = r.hex_area_factor if part.shape == "S" else r.round_area_factor
    weight = area * r.material(part.material).density * hex_cm * hex_cm * tl_cm / 1000
    rm_cost = weight * cost.raw_material_rate
    setting = (cost.setting_time_min * r.setting_rate_rs_per_min / cost.quantity
               if cost.quantity > 0 else 0.0)
    cutting = y * r.cutting_rs_per_mm
    machining = cycle_time_min * r.machining_rate_rs_per_min
    plating = weight * r.plating_factor * r.plating_rate
    bought_out = cost.caps + cost.crimp_n + cost.cn + cost.was + cost.o_ring + cost.sr_ring
    if include_nut_ferrule:
        bought_out += cost.nut_red_n + cost.ferrule_wn
    net = rm_cost + setting + cutting + machining + plating + bought_out
    sp = net * cost.margin
    return CostBreakdown(
        hex_cm=hex_cm, tl_cm=tl_cm, rm_weight_kg=weight, rm_cost=rm_cost, setting=setting,
        cutting=cutting, cycle_time_min=cycle_time_min, machining=machining, plating=plating,
        bought_out=bought_out, net=net, selling_price=sp, total_value=sp * cost.quantity,
    )
