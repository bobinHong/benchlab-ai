from pathlib import Path

import pytest

from benchlab.cli import load_cfg, main
from benchlab.dut import LdoParams, solve
from benchlab.instruments import read_logic_csv
from benchlab.logic import analyze
from benchlab.spice import find_backend, run_point, netlist_for

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = (ROOT / "circuits/ldo_3v3.cir").read_text(encoding="utf-8")


def test_regulation_and_dropout():
    p = LdoParams()
    assert abs(solve(p, 12, 0.1)["vout"] - 3.3 * (1 - 0.004 * 0.1)) < 1e-9
    d = solve(p, 3.8, 0.5)
    assert d["dropout"] and d["vout"] < 3.0


def test_netlist_fully_rendered():
    net = netlist_for(TEMPLATE, LdoParams(), 5.0, 0.1)
    assert "{" not in net.split("\n", 1)[1].replace("{VIN}", "").replace("{ILOAD}", "")


def test_spice_matches_analytic_when_available():
    kind, h = find_backend("auto")
    if kind == "analytic":
        pytest.skip("ngspice 없음")
    p = LdoParams(rsrc=0.12)
    for vin, il in [(3.8, 0.3), (5.0, 0.1), (12, 0.5)]:
        s = run_point((kind, h), TEMPLATE, p, vin, il)
        assert s["converged"]
        assert abs(s["vout"] - solve(p, vin, il)["vout"]) < 1e-3


def test_logic_sample():
    dt, data = read_logic_csv(ROOT / "samples/logic_capture_sample.csv")
    r = analyze(dt, data)
    assert r["delay_ms"] is not None and r["delay_ms"] > 0.5
    assert r["glitches"] >= 1


def test_full_pipeline_virtual(tmp_path):
    assert main(["all", "-c", str(ROOT / "config/bench_virtual.yaml"), "-o", str(tmp_path), "--backend", "analytic"]) == 0
    rep = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert "판정 불일치 0점" in rep
    assert (tmp_path / "vout_vs_vin.png").exists()
