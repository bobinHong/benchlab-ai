"""시험 대상(DUT) 동작 모델: 3.3 V LDO (AMS1117 계열을 일반화한 행동 모델, 특정 제품 아님).

SPICE 넷리스트(circuits/ldo_3v3.cir)와 같은 식을 파이썬으로도 풀어
(1) ngspice가 없는 PC의 해석 백엔드, (2) 가상 계측기의 '실제 보드' 역할을 한다.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict, replace


@dataclass
class LdoParams:
    vset: float = 3.300      # 무부하 출력 [V]
    kload: float = 0.004     # 부하 레귤레이션 [1/A] (1 A에서 -0.4 %)
    vdo0: float = 0.95       # 무부하 드롭아웃 [V]
    rdo: float = 0.30        # 드롭아웃 증가분 [ohm]
    iq: float = 0.005        # 무효 전류 [A]
    rsrc: float = 0.0        # 전원 리드·커넥터 저항 [ohm] (이상화하면 0)
    pd_max: float = 1.2      # 열차단 전 허용 손실 [W] (SOT-223, 동박 작음)
    en_delay_ms: float = 0.8 # EN→PG 기본 지연 [ms]

    def as_dict(self) -> dict:
        return asdict(self)

    def with_(self, **kw) -> "LdoParams":
        return replace(self, **kw)


def solve(p: LdoParams, vin: float, iload: float) -> dict:
    """정상상태 동작점. 입력 리드 저항 때문에 vin_dut가 Iin에 의존 → 고정점 반복."""
    iin = iload + p.iq
    for _ in range(50):
        vin_dut = vin - p.rsrc * iin
        v_reg = p.vset * (1 - p.kload * iload)
        v_do = vin_dut - p.vdo0 - p.rdo * iload
        vout = max(0.0, min(v_reg, v_do))
        iin_new = iload + p.iq
        if abs(iin_new - iin) < 1e-12:
            break
        iin = iin_new
    pd = (vin_dut - vout) * iload + vin_dut * p.iq
    return {
        "vin": vin, "iload": iload, "vin_dut": vin_dut, "vout": vout,
        "iin": iin, "pd": pd, "eff": (vout * iload) / (vin * iin) if vin * iin > 0 else 0.0,
        "dropout": v_do < v_reg, "thermal_risk": pd > p.pd_max,
    }


def pg_delay_ms(p: LdoParams, vin: float, iload: float) -> float | None:
    """EN 상승 후 PG(출력 ≥ 90 %)까지 시간. 헤드룸이 작을수록 출력 상승이 느려진다(경험식)."""
    op = solve(p, vin, iload)
    if op["vout"] < 0.9 * p.vset:
        return None  # PG 영영 안 뜸
    headroom = max(op["vin_dut"] - op["vout"], 0.05)
    return p.en_delay_ms + 0.25 / headroom + 0.4 * iload
