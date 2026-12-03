"""가상 계측대: 장비가 없어도 전체 흐름을 그대로 돌리기 위한 모의 SCPI 장비.

'실제 보드' 파라미터는 시뮬 값과 일부러 다르게 둔다(출력 오프셋 +12 mV, 리드 저항 0.12 Ω,
드롭아웃 저항 증가) → 시뮬 vs 실측 비교 단계에서 차이가 어떻게 잡히는지 보여주기 위함.
"""
from __future__ import annotations

import random
from pathlib import Path

from .dut import LdoParams, solve, pg_delay_ms

TRUE_BOARD = LdoParams(vset=3.312, kload=0.005, vdo0=0.98, rdo=0.34, iq=0.0055, rsrc=0.12)


class VirtualBench:
    def __init__(self, board: LdoParams = TRUE_BOARD, seed: int = 7):
        self.b = board
        self.rng = random.Random(seed)
        self.vset = 0.0
        self.ilim = 1.0
        self.psu_on = False
        self.iload = 0.0
        self.load_on = False

    def state(self) -> dict:
        if not self.psu_on:
            return {"vout": 0.0, "iin": 0.0, "vpsu": 0.0, "iload": 0.0}
        il = self.iload if self.load_on else 0.0
        op = solve(self.b, self.vset, il)
        if op["iin"] > self.ilim:  # 전원 CC 모드로 떨어짐
            op["vout"] *= self.ilim / op["iin"]
            op["iin"] = self.ilim
        if op["thermal_risk"]:  # 열차단 흉내: 출력이 주저앉음
            op["vout"] *= 0.6
        return {"vout": op["vout"], "iin": op["iin"], "vpsu": self.vset, "iload": il}

    def n(self, sigma: float) -> float:
        return self.rng.gauss(0, sigma)


class _MockTr:
    def __init__(self, bench: VirtualBench, role: str):
        self.b, self.role = bench, role

    def close(self):
        pass

    def write(self, cmd: str):
        b, u = self.b, cmd.upper().split()
        head = u[0]
        if self.role == "psu":
            if head.startswith("VOLT"):
                b.vset = float(u[1])
            elif head.startswith("CURR"):
                b.ilim = float(u[1])
            elif head.startswith("OUTP"):
                b.psu_on = u[1] == "ON"
        elif self.role == "load":
            if head.startswith("CURR"):
                b.iload = float(u[1])
            elif head.startswith("INP"):
                b.load_on = u[1] == "ON"

    def query(self, cmd: str) -> str:
        b, s = self.b, self.b.state()
        q = cmd.upper()
        if q == "*IDN?":
            return {"psu": "OWON,SPE8205,VIRTUAL,0.0", "dmm": "OWON,XDM1241,VIRTUAL,0.0",
                    "load": "OWON,OEL1530,VIRTUAL,0.0"}[self.role]
        if self.role == "psu":
            return f"{s['vpsu'] + b.n(0.003):.3f}" if "VOLT" in q else f"{s['iin'] + b.n(0.001):.4f}"
        if self.role == "dmm":
            return f"{s['vout'] + b.n(0.0003):.5f}"
        if self.role == "load":
            return f"{s['vout'] - 0.02 * s['iload'] + b.n(0.002):.3f}" if "VOLT" in q else f"{s['iload'] + b.n(0.0005):.4f}"
        raise ValueError(cmd)


def mock_transport(bench: VirtualBench, role: str):
    return _MockTr(bench, role)


class VirtualLogic:
    """EN(전원 투입)과 PG(출력 ≥ 90 %) 파형을 sigrok CSV 형식으로 만들어 준다.
    드롭아웃 경계(헤드룸이 드롭아웃 전압 +0.15 V 안쪽)면 PG에 짧은 글리치(리플로 문턱을 넘나듦)를 넣는다."""

    def __init__(self, bench: VirtualBench, samplerate: float = 1e5, time_ms: float = 20):
        self.b, self.sr, self.t = bench, samplerate, time_ms
        self.out = None

    def capture_async(self, out_csv: Path):
        self.out = out_csv

    def wait(self) -> Path:
        b = self.b
        n = int(self.sr * self.t / 1000)
        t_en = int(0.1 * n)
        il = b.iload if b.load_on else 0.0
        d = pg_delay_ms(b.b, b.vset, il)
        op = solve(b.b, b.vset, il)
        headroom = op["vin_dut"] - op["vout"]
        pg_at = None if d is None else t_en + int(d * self.sr / 1000 * (1 + b.n(0.02)))
        glitches = []
        if pg_at is not None and headroom < b.b.vdo0 + b.b.rdo * il + 0.15:  # 드롭아웃 경계: 리플이 PG 문턱을 넘나듦
            for _ in range(b.rng.randint(2, 5)):
                st = b.rng.randint(pg_at + 10, n - 20)
                glitches.append((st, st + b.rng.randint(2, 8)))
        with open(self.out, "w", encoding="utf-8", newline="") as f:
            f.write(f"; Samplerate: {self.sr / 1e3:g} kHz\nEN,PG\n")
            for i in range(n):
                en = 1 if i >= t_en else 0
                pg = 1 if pg_at is not None and i >= pg_at else 0
                if any(a <= i < z for a, z in glitches):
                    pg = 0
                f.write(f"{en},{pg}\n")
        return self.out
