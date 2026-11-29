"""Cost-sheet rates: every constant in the costing formulas, editable.

Defaults reproduce the 'Straight' sheet. The Bosch sheet uses other values
(e.g. hex factor 0.866, cutting 0.07-0.08, machining 3.66-4.5, plating x25,
margin 1.35, RM 95); set them here to reproduce it.
"""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, Field

from .machine import DATA_DIR

RATES_PATH = DATA_DIR / "rates.json"


class Material(BaseModel):
    density: float = Field(description="g/cm3, e.g. 7.85 for steel")
    rm_rate: float = Field(description="Default raw-material rate, Rs/kg")


class CostRates(BaseModel):
    machining_rate_rs_per_min: float = 3.75     # Machining = cycle time x this
    setting_rate_rs_per_min: float = 3.66       # Setting = setting time x this / qty
    default_setting_time_min: float = 180.0
    cutting_rs_per_mm: float = 0.06             # Cutting = hex (Y) x this
    plating_factor: float = 0.6                 # Plating = weight x factor x rate
    plating_rate: float = 24.0
    hex_area_factor: float = 0.8666             # weight = factor x density x d^2 x Tl / 1000
    round_area_factor: float = 0.7854
    facing_allowance_mm: float = 6.0            # Tl = (L + allowance) / 10
    default_margin: float = 1.3
    materials: dict[str, Material] = Field(default_factory=lambda: {
        "CS": Material(density=7.85, rm_rate=85.0),
    })

    def material(self, code: str) -> Material:
        """Material by code (case-insensitive), falling back to CS, then to steel."""
        by_code = {k.upper(): v for k, v in self.materials.items()}
        return by_code.get((code or "").strip().upper()) or by_code.get("CS") \
            or Material(density=7.85, rm_rate=85.0)

    def knows_material(self, code: str) -> bool:
        return (code or "").strip().upper() in {k.upper() for k in self.materials}


def load_rates(path: Path = RATES_PATH) -> CostRates:
    path = Path(path)
    if not path.exists():
        return CostRates()
    return CostRates.model_validate(json.loads(path.read_text()))


def save_rates(rates: CostRates, path: Path = RATES_PATH) -> None:
    Path(path).write_text(rates.model_dump_json(indent=2) + "\n")
