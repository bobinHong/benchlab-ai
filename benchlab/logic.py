"""로직 캡처 분석: EN→PG 지연, PG 글리치(짧은 low 펄스) 검출."""
from __future__ import annotations


def edges(sig: list[int]) -> list[tuple[int, int]]:
    """(샘플 인덱스, 새 값) 목록"""
    return [(i, sig[i]) for i in range(1, len(sig)) if sig[i] != sig[i - 1]]


def analyze(dt: float, data: dict[str, list[int]], en: str = "EN", pg: str = "PG",
            glitch_max_s: float = 200e-6) -> dict:
    e_en = [i for i, v in edges(data[en]) if v == 1]
    e_pg = edges(data[pg])
    res = {"en_rise_s": None, "pg_rise_s": None, "delay_ms": None, "glitches": 0, "glitch_list_ms": []}
    if not e_en:
        return res
    t0 = e_en[0]
    res["en_rise_s"] = round(t0 * dt, 9)
    rise = next((i for i, v in e_pg if v == 1 and i >= t0), None)
    if rise is None:
        return res
    res["pg_rise_s"] = round(rise * dt, 9)
    res["delay_ms"] = round((rise - t0) * dt * 1e3, 6)
    # PG가 올라간 뒤 짧게 떨어졌다 돌아오는 펄스 = 글리치
    after = [(i, v) for i, v in e_pg if i > rise]
    for (i1, v1), (i2, v2) in zip(after, after[1:]):
        if v1 == 0 and v2 == 1 and (i2 - i1) * dt <= glitch_max_s:
            res["glitches"] += 1
            res["glitch_list_ms"].append(round(i1 * dt * 1e3, 3))
    return res
