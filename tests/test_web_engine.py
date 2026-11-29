"""The browser engine (web/engine.js) must give the same answers as the Python package."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from hydroquote import (CostInputs, CostRates, Material, calibrate, compute_cost,
                        estimate_cycle_time, load_machine, load_reference_parts)

ROOT = Path(__file__).resolve().parent.parent
NODE = shutil.which("node")
# Non-default values for every rate, so the parity check exercises each one.
BOSCH_LIKE = CostRates(
    machining_rate_rs_per_min=4.5, setting_rate_rs_per_min=3.66, default_setting_time_min=150,
    cutting_rs_per_mm=0.08, plating_factor=0.6, plating_rate=25, hex_area_factor=0.866,
    round_area_factor=0.7854, facing_allowance_mm=5, default_margin=1.35,
    materials={"CS": Material(density=7.85, rm_rate=95), "BR": Material(density=8.45, rm_rate=900)})

SCRIPT = """
const HQ = require(process.argv[1]);
const input = JSON.parse(require("fs").readFileSync(0, "utf8"));
const parts = input.refs.map(r => ({...r, part: HQ.normalizePart(r.part)}));
const est = parts.map(r => HQ.estimateCycleTime(r.part, input.machine));
const cal = HQ.calibrate(parts, input.machine, 0.25);
const rates = HQ.normalizeRates(input.rates);
const cost = parts.map((r, i) => HQ.computeCost({...r.part, shape: i % 2 ? "R" : "S", material: i === 2 ? "br" : "CS"},
  {caps: 4, o_ring: 7, nut_red_n: 20, quantity: [5, 50, 0, 500, 7][i], raw_material_rate: 95, margin: 1.35}, 4.5, rates, false));
process.stdout.write(JSON.stringify({
  physics: est.map(e => e.physics_min),
  ops: est.map(e => [...e.operations, ...e.noncut].map(o => [o.operation, o.cut_s])),
  cal, cost: cost.map(c => [c.rm_weight_kg, c.setting, c.net, c.selling_price]),
  defaultMachine: HQ.DEFAULT_MACHINE, defaultRates: HQ.DEFAULT_RATES,
}));
"""


@pytest.fixture(scope="module")
def js():
    if not NODE:
        pytest.skip("node not installed")
    machine = load_machine()
    refs = [json.loads(r.model_dump_json()) for r in load_reference_parts()]
    out = subprocess.run(
        [NODE, "-e", SCRIPT, str(ROOT / "web" / "engine.js")],
        input=json.dumps({"refs": refs, "machine": machine.model_dump(),
                          "rates": json.loads(BOSCH_LIKE.model_dump_json())}),
        capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def test_physics_and_operations_match(js):
    machine = load_machine()
    for i, ref in enumerate(load_reference_parts()):
        est = estimate_cycle_time(ref.part, machine)
        assert js["physics"][i] == pytest.approx(est.physics_min, rel=1e-9)
        py_ops = [(o.operation, o.cut_s) for o in est.operations + est.noncut]
        assert [o[0] for o in js["ops"][i]] == [o[0] for o in py_ops]
        assert [o[1] for o in js["ops"][i]] == pytest.approx([o[1] for o in py_ops], rel=1e-9)


def test_calibration_matches(js):
    cal = calibrate(load_reference_parts(), load_machine(), 0.25)
    for key in ("cut_factor", "overhead_min", "mode", "n_parts", "mae_min", "loo_mae_min",
                "baseline_loo_mae_min"):
        assert js["cal"][key] == getattr(cal, key), key


def test_cost_matches(js):
    for i, ref in enumerate(load_reference_parts()):
        qty = [5, 50, 0, 500, 7][i]
        part = ref.part.model_copy(update={"shape": "R" if i % 2 else "S",
                                           "material": "br" if i == 2 else "CS"})
        c = compute_cost(part, CostInputs(caps=4, o_ring=7, nut_red_n=20, quantity=qty,
                                          raw_material_rate=95, margin=1.35), 4.5, BOSCH_LIKE)
        assert js["cost"][i] == pytest.approx([c.rm_weight_kg, c.setting, c.net, c.selling_price],
                                              rel=1e-12)


def test_default_machine_matches_profile(js):
    assert js["defaultMachine"] == json.loads((ROOT / "data" / "machine_profile.json").read_text())


def test_default_rates_match_rates_file(js):
    assert js["defaultRates"] == json.loads((ROOT / "data" / "rates.json").read_text())
