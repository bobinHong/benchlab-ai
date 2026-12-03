"""시뮬 스윕과 실측(계측대) 스윕. 같은 (vin, iload) 격자를 돈다."""
from __future__ import annotations

import itertools
import time
from pathlib import Path

from .dut import LdoParams
from .instruments import PowerSupply, Multimeter, ElectronicLoad, LogicAnalyzer, read_logic_csv
from .logic import analyze
from .spice import find_backend, run_point
from .transport import open_transport
from .virtual import VirtualBench, VirtualLogic, mock_transport


def grid(cfg: dict) -> list[tuple[float, float]]:
    g = cfg["grid"]
    return list(itertools.product(g["vin"], g["iload"]))


def sim_sweep(cfg: dict, params: LdoParams, backend_pref: str = "auto", log=print) -> tuple[str, list[dict]]:
    template = Path(cfg["netlist"]).read_text(encoding="utf-8")
    backend = find_backend(backend_pref)
    log(f"[sim] 백엔드: {backend[0]}")
    rows = []
    for vin, il in grid(cfg):
        r = run_point(backend, template, params, vin, il)
        rows.append(r)
    bad = sum(not r["converged"] for r in rows)
    log(f"[sim] {len(rows)}점 실행, 수렴 실패 {bad}점 제외")
    return backend[0], [r for r in rows if r["converged"]]


class Bench:
    """config의 bench.mode: virtual | real"""

    def __init__(self, cfg: dict):
        bc = cfg["bench"]
        self.mode = bc.get("mode", "virtual")
        cmds = bc.get("commands", {})
        if self.mode == "virtual":
            vb = VirtualBench(seed=bc.get("seed", 7))
            tr = lambda role: mock_transport(vb, role)  # noqa: E731
            self.la = VirtualLogic(vb) if bc.get("logic", True) else None
        else:
            tr = lambda role: open_transport(bc[role])  # noqa: E731
            self.la = LogicAnalyzer(bc["logic"]) if bc.get("logic") else None
        self.psu = PowerSupply(tr("psu"), cmds.get("psu"))
        self.dmm = Multimeter(tr("dmm"), cmds.get("dmm"))
        self.load = ElectronicLoad(tr("load"), cmds.get("load"))
        self.settle = bc.get("settle_s", 0.0 if self.mode == "virtual" else 0.5)
        self.ilim = bc.get("psu_ilim", 1.5)

    def identify(self) -> dict:
        return {"psu": self.psu.idn(), "dmm": self.dmm.idn(), "load": self.load.idn()}

    def safe_off(self):
        for f in (lambda: self.load.input(False), lambda: self.psu.output(False)):
            try:
                f()
            except Exception:
                pass

    def close(self):
        self.safe_off()
        for d in (self.psu, self.dmm, self.load):
            d.close()


def bench_sweep(cfg: dict, outdir: Path, log=print) -> list[dict]:
    b = Bench(cfg)
    log(f"[bench] 모드 {b.mode}: {b.identify()}")
    b.dmm.setup_vdc()
    rows = []
    capdir = outdir / "logic"
    capdir.mkdir(parents=True, exist_ok=True)
    try:
        for vin, il in grid(cfg):
            b.safe_off()
            b.psu.set(vin, b.ilim)
            b.load.set_cc(il)
            b.load.input(True)
            cap = None
            if b.la:  # 캡처를 먼저 걸고 전원 투입 → EN(전원)→PG 타이밍 기록
                cap = capdir / f"cap_vin{vin:.2f}_i{il:.3f}.csv"
                b.la.capture_async(cap)
            b.psu.output(True)
            time.sleep(b.settle)
            vout = b.dmm.read(3)
            vpsu, iin = b.psu.measure()
            vload, iload_m = b.load.measure()
            row = {"vin": vin, "iload": il, "vout": vout, "vpsu": vpsu, "iin": iin,
                   "iload_meas": iload_m, "vload": vload,
                   "eff": vout * iload_m / (vpsu * iin) if vpsu * iin > 0 else 0.0}
            if cap:
                dt, data = read_logic_csv(b.la.wait())
                la = analyze(dt, data)
                row.update(pg_delay_ms=la["delay_ms"], pg_glitches=la["glitches"])
            rows.append(row)
            log(f"[bench] Vin={vin:5.2f} V  I={il:5.3f} A  →  Vout={vout:.4f} V  Iin={iin:.4f} A")
    finally:
        b.close()
    return rows
