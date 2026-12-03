"""시뮬·실측 병합 → 판정 → CSV·그래프·마크다운 리포트."""
from __future__ import annotations

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from matplotlib import font_manager as _fm
_have = {f.name for f in _fm.fontManager.ttflist}
plt.rcParams["font.family"] = [f for f in ("Malgun Gothic", "AppleGothic", "NanumGothic", "Noto Sans CJK KR") if f in _have] + ["DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["font.size"] = 11


def write_csv(path: Path, rows: list[dict]):
    if not rows:
        return
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        for r in rows:
            w.writerow({k: (f"{v:.6g}" if isinstance(v, float) else v) for k, v in r.items()})


def read_csv(path: Path) -> list[dict]:
    out = []
    with open(path, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            out.append({k: _num(v) for k, v in r.items()})
    return out


def _num(v):
    if v in ("", "None"):
        return None
    if v in ("True", "False"):
        return v == "True"
    try:
        return float(v)
    except ValueError:
        return v


def merge(sim: list[dict], meas: list[dict], spec: dict) -> list[dict]:
    key = lambda r: (round(r["vin"], 4), round(r["iload"], 4))  # noqa: E731
    sm = {key(r): r for r in sim}
    out = []
    vnom, tol = spec["vout_nom"], spec["vout_tol_pct"] / 100
    for m in meas:
        s = sm.get(key(m))
        row = {"vin": m["vin"], "iload": m["iload"],
               "vout_sim": s["vout"] if s else None, "vout_meas": m["vout"],
               "iin_sim": s["iin"] if s else None, "iin_meas": m["iin"],
               "eff_sim": s["eff"] if s else None, "eff_meas": m["eff"],
               "pg_delay_ms": m.get("pg_delay_ms"), "pg_glitches": m.get("pg_glitches")}
        row["err_mv"] = (m["vout"] - s["vout"]) * 1e3 if s else None
        in_spec = abs(m["vout"] - vnom) <= vnom * tol
        glitch_ok = not m.get("pg_glitches")
        delay_ok = m.get("pg_delay_ms") is not None and m["pg_delay_ms"] <= spec["pg_delay_max_ms"] \
            if "pg_delay_ms" in m else True
        row["sim_pass"] = s is not None and abs(s["vout"] - vnom) <= vnom * tol
        if s is not None and spec.get("sim_thermal_check") and s.get("thermal_risk"):
            row["sim_pass"] = False  # 시뮬 회로엔 열차단이 없으므로 손실 계산으로 판정
        margin = spec.get("sim_headroom_margin_v")
        if s is not None and margin and (s["vin_dut"] - s["vout"]) - s["vdo"] < margin:
            row["sim_pass"] = False  # 드롭아웃 경계: 리플로 PG가 흔들리는 구간은 여유를 두고 불합격
        row["meas_pass"] = in_spec and glitch_ok and delay_ok
        row["mismatch"] = row["sim_pass"] != row["meas_pass"]
        out.append(row)
    return out


def plots(merged: list[dict], outdir: Path, spec: dict) -> list[Path]:
    files = []
    loads = sorted({r["iload"] for r in merged})
    fig, ax = plt.subplots(figsize=(7, 4.2))
    for i, il in enumerate(loads):
        rs = sorted((r for r in merged if r["iload"] == il), key=lambda r: r["vin"])
        col = f"C{i}"
        ax.plot([r["vin"] for r in rs], [r["vout_sim"] for r in rs], "--", color=col, alpha=.7)
        ax.plot([r["vin"] for r in rs], [r["vout_meas"] for r in rs], "o-", color=col, ms=4, label=f"{il * 1e3:.0f} mA")
    v, t = spec["vout_nom"], spec["vout_tol_pct"] / 100
    ax.axhspan(v * (1 - t), v * (1 + t), color="green", alpha=.08, label="허용 범위")
    ax.set_xlabel("입력 전압 Vin [V]"); ax.set_ylabel("출력 전압 Vout [V]")
    ax.set_title("시뮬(점선) vs 실측(실선) — 드롭아웃 곡선"); ax.grid(alpha=.3); ax.legend(fontsize=8)
    ax.set_ylim(v * 0.6, v * 1.08)
    f = outdir / "vout_vs_vin.png"; fig.tight_layout(); fig.savefig(f, dpi=130); plt.close(fig); files.append(f)

    fig, ax = plt.subplots(figsize=(7, 4.2))
    vins = sorted({r["vin"] for r in merged})
    import numpy as np
    z = np.array([[next(r["err_mv"] for r in merged if r["vin"] == vv and r["iload"] == il) for vv in vins] for il in loads])
    im = ax.imshow(z, aspect="auto", origin="lower", cmap="RdBu_r", vmin=-max(abs(z).max(), 1), vmax=max(abs(z).max(), 1))
    ax.set_xticks(range(len(vins)), [f"{v:g}" for v in vins]); ax.set_yticks(range(len(loads)), [f"{l * 1e3:.0f}" for l in loads])
    ax.set_xlabel("Vin [V]"); ax.set_ylabel("부하 [mA]"); ax.set_title("실측 − 시뮬 오차 [mV]")
    for (yi, xi), val in np.ndenumerate(z):
        dark = abs(val) > 0.5 * max(abs(z).max(), 1)
        ax.text(xi, yi, f"{val:.0f}", ha="center", va="center", fontsize=9, color="white" if dark else "black")
    fig.colorbar(im); f = outdir / "error_heatmap.png"; fig.tight_layout(); fig.savefig(f, dpi=130); plt.close(fig); files.append(f)

    if any(r["pg_delay_ms"] is not None for r in merged):
        fig, ax = plt.subplots(figsize=(7, 4.2))
        for i, il in enumerate(loads):
            rs = sorted((r for r in merged if r["iload"] == il and r["pg_delay_ms"] is not None), key=lambda r: r["vin"])
            ax.plot([r["vin"] for r in rs], [r["pg_delay_ms"] for r in rs], "o-", ms=4, label=f"{il * 1e3:.0f} mA")
            gl = [r for r in rs if r["pg_glitches"]]
            ax.scatter([r["vin"] for r in gl], [r["pg_delay_ms"] for r in gl], s=120, facecolors="none", edgecolors="red")
        ax.axhline(spec["pg_delay_max_ms"], color="red", ls=":", label="지연 한계")
        ax.set_xlabel("Vin [V]"); ax.set_ylabel("EN→PG 지연 [ms]"); ax.set_title("로직분석기: 기동 지연 (빨간 원 = PG 글리치)")
        ax.grid(alpha=.3); ax.legend(fontsize=8)
        f = outdir / "pg_timing.png"; fig.tight_layout(); fig.savefig(f, dpi=130); plt.close(fig); files.append(f)
    return files


def markdown(merged: list[dict], outdir: Path, meta: dict, imgs: list[Path]) -> Path:
    n = len(merged)
    sp = sum(r["sim_pass"] for r in merged)
    mp = sum(r["meas_pass"] for r in merged)
    mism = [r for r in merged if r["mismatch"]]
    errs = [abs(r["err_mv"]) for r in merged if r["err_mv"] is not None]
    # 최소 동작 입력(전 부하에서 실측 PASS가 시작되는 Vin)
    loads = sorted({r["iload"] for r in merged})
    minvin = {}
    for il in loads:
        ok = sorted(r["vin"] for r in merged if r["iload"] == il and r["meas_pass"])
        minvin[il] = ok[0] if ok else None
    L = [f"# 시험 리포트 — {meta['title']}", "",
         f"- 시뮬 백엔드: `{meta['backend']}` / 계측 모드: `{meta['bench_mode']}`",
         f"- 조건 {n}점: 시뮬 PASS {sp}, 실측 PASS {mp}, **시뮬·실측 판정 불일치 {len(mism)}점**",
         f"- |실측−시뮬| 평균 {sum(errs) / len(errs):.1f} mV, 최대 {max(errs):.1f} mV", "",
         "## 부하별 최소 동작 입력 전압 (실측)", "", "| 부하 | 최소 Vin |", "|---|---|"]
    L += [f"| {il * 1e3:.0f} mA | {'-' if v is None else f'{v:g} V'} |" for il, v in minvin.items()]
    L += ["", "## 판정 불일치 조건 (시뮬은 통과·실측은 실패, 또는 반대)", "",
          "| Vin | 부하 | Vout 시뮬 | Vout 실측 | 오차 mV | PG 글리치 |", "|---|---|---|---|---|---|"]
    for r in mism:
        L.append(f"| {r['vin']:g} | {r['iload'] * 1e3:.0f} mA | {r['vout_sim']:.4f} | {r['vout_meas']:.4f} | {r['err_mv']:.1f} | {r['pg_glitches'] or 0} |")
    if not mism:
        L.append("| - | - | - | - | - | - |")
    L += [""] + [f"![{p.stem}]({p.name})" for p in imgs]
    f = outdir / "report.md"
    f.write_text("\n".join(L) + "\n", encoding="utf-8")
    return f
