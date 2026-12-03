"""발표자료 '디버깅 과정' 표를 재현한다: 같은 실측(meas.csv)에 시뮬 가정을 단계별로 고쳐 가며 불일치 수를 센다.
python tools/debug_story.py -o results"""
import argparse, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from benchlab.cli import load_cfg
from benchlab.dut import LdoParams
from benchlab.report import read_csv, merge
from benchlab.sweep import sim_sweep

ap = argparse.ArgumentParser(); ap.add_argument("-c", default="config/bench_virtual.yaml"); ap.add_argument("-o", default="results")
a = ap.parse_args()
cfg = load_cfg(a.c); meas = read_csv(Path(a.o) / "meas.csv")
base = LdoParams(**cfg["sim_params"])
stages = [
    ("1. 이상화 시뮬 (리드 저항 0, 열 판정 없음)", base.with_(rsrc=0.0), {}),
    ("2. 리드·커넥터 저항 0.12 Ω 반영", base, {}),
    ("3. 손실 > 1.2 W 열차단 판정 추가", base, {"sim_thermal_check": True}),
    ("4. 드롭아웃 여유 0.2 V 판정 추가", base, {"sim_thermal_check": True, "sim_headroom_margin_v": 0.2}),
]
out = []
for name, p, th in stages:
    _, sim = sim_sweep(cfg, p, log=lambda *x: None)
    m = merge(sim, meas, {**cfg["spec"], **th})
    mis = [r for r in m if r["mismatch"]]
    glitch_only = sum(1 for r in mis if r["pg_glitches"])
    drop = [abs(r["err_mv"]) for r in m if r["vin"] <= 4.4 and r["iload"] >= 0.1]
    out.append({"stage": name, "dropout_mean_err_mv": round(sum(drop) / len(drop), 1), "mismatch": len(mis), "of_which_pg_glitch": glitch_only,
                "max_abs_err_mv_in_spec": round(max(abs(r["err_mv"]) for r in m if r["meas_pass"]), 1)})
for r in out:
    print(f"{r['stage']:<40} 불일치 {r['mismatch']:2d}점 (PG 글리치 {r['of_which_pg_glitch']}점)  드롭아웃 구간 평균오차 {r['dropout_mean_err_mv']} mV")
(Path(a.o) / "debug_story.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
