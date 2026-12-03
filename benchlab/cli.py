"""python -m benchlab <명령> -c config/bench_virtual.yaml

  sim      SPICE 조건 스윕만 (results/sim.csv)
  bench    계측대 스윕만    (results/meas.csv + logic/*.csv)
  compare  sim.csv + meas.csv → 판정·그래프·report.md
  all      sim → bench → compare
  idn      연결된 장비 *IDN? 확인
  logic    로직 캡처 CSV 하나 분석 (--file)
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import yaml

from .dut import LdoParams
from .instruments import read_logic_csv
from .logic import analyze
from .report import write_csv, read_csv, merge, plots, markdown
from .sweep import sim_sweep, bench_sweep, Bench


def load_cfg(path: str) -> dict:
    cfg = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    base = Path(path).resolve().parent.parent
    cfg["netlist"] = str((base / cfg["netlist"]).resolve())
    return cfg


def main(argv=None):
    ap = argparse.ArgumentParser(prog="benchlab", description="SPICE 스윕 + 계측기 자동 시험 + 시뮬/실측 비교")
    ap.add_argument("cmd", choices=["sim", "bench", "compare", "all", "idn", "logic"])
    ap.add_argument("-c", "--config", default="config/bench_virtual.yaml")
    ap.add_argument("-o", "--out", default="results")
    ap.add_argument("--backend", default="auto", choices=["auto", "dll", "cli", "analytic"])
    ap.add_argument("--file", help="logic 명령용 CSV")
    a = ap.parse_args(argv)

    if a.cmd == "logic":
        dt, data = read_logic_csv(Path(a.file))
        print(json.dumps(analyze(dt, data), ensure_ascii=False, indent=2))
        return 0

    cfg = load_cfg(a.config)
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    params = LdoParams(**cfg.get("sim_params", {}))
    meta = {"title": cfg.get("title", "LDO 시험"), "backend": "-", "bench_mode": cfg["bench"].get("mode")}

    if a.cmd == "idn":
        b = Bench(cfg)
        print(json.dumps(b.identify(), ensure_ascii=False, indent=2)); b.close()
        return 0
    if a.cmd in ("sim", "all"):
        meta["backend"], sim = sim_sweep(cfg, params, a.backend)
        write_csv(out / "sim.csv", sim)
    if a.cmd in ("bench", "all"):
        write_csv(out / "meas.csv", bench_sweep(cfg, out))
    if a.cmd in ("compare", "all"):
        sim = read_csv(out / "sim.csv"); meas = read_csv(out / "meas.csv")
        if meta["backend"] == "-" and sim:
            meta["backend"] = sim[0].get("backend", "-")
        m = merge(sim, meas, cfg["spec"])
        write_csv(out / "compare.csv", m)
        rep = markdown(m, out, meta, plots(m, out, cfg["spec"]))
        print(f"[report] {rep.resolve()}")
    return 0
